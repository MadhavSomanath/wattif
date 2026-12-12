import numpy as np
import pandas as pd

from wattif import features
from wattif.backtest import pinball
from wattif.ingest.calendar import day_flags, settlement_calendar
from wattif.models import quantile_lgbm


def synthetic(days: int = 120, seed: int = 0) -> pd.DataFrame:
    cal = settlement_calendar("2024-01-01", str(pd.Timestamp("2024-01-01") + pd.Timedelta(days=days - 1))[:10])
    t = cal.merge(day_flags(cal.settlement_date), on="settlement_date")
    rng = np.random.default_rng(seed)
    n = len(t)
    t["demand_outturn"] = 25000 + 5000 * np.sin(t.settlement_period / 48 * 2 * np.pi) + rng.normal(0, 500, n)
    t["nd"] = t["demand_outturn"]
    t["neso_forecast"] = t["demand_outturn"] + rng.normal(0, 300, n)
    t["embedded_solar_capacity_mw"] = 20000.0
    t["embedded_wind_capacity_mw"] = 6000.0
    for w in features.WEATHER:
        t[w] = rng.normal(10, 3, n)
        t[f"{w}_d2"] = t[w] + rng.normal(0, 1, n)
    return t


def test_no_future_leakage():
    """Changing anything from 09:00 on D-1 onward must not change the features for day D (P11)."""
    t = synthetic()
    d = pd.Timestamp("2024-03-15")
    before = features.build(t, forecast_weather=True)
    date = pd.to_datetime(t.settlement_date)
    # From 09:00 on D-1 (period 19) onward; capacities are daily, so all of D-1 for those.
    later = (date > d - pd.Timedelta(days=1)) | ((date == d - pd.Timedelta(days=1)) & (t.settlement_period >= 19))
    t2 = t.copy()
    t2.loc[later, ["demand_outturn", "nd"]] *= 3
    t2.loc[date >= d - pd.Timedelta(days=1), ["embedded_solar_capacity_mw", "embedded_wind_capacity_mw"]] *= 3
    t2.loc[later, features.WEATHER] += 50  # actual weather is unknown at decision time
    after = features.build(t2, forecast_weather=True)
    rows = pd.to_datetime(before.settlement_date) == d
    cols = [c for c in features.FEATURES if c not in features.WEATHER + ["temp_day_mean"]] + ["level"]
    pd.testing.assert_frame_equal(before.loc[rows, cols], after.loc[rows, cols])
    # and the D-1 morning really is used, so the test above is not vacuous
    t3 = t.copy()
    t3.loc[(date == d - pd.Timedelta(days=1)) & (t.settlement_period <= 16), "demand_outturn"] *= 3
    assert (features.build(t3, forecast_weather=True).loc[rows, "morning_d1"] != before.loc[rows, "morning_d1"]).all()


def test_lookbacks_skip_holidays():
    """A normal day a week after a holiday looks back to the last ordinary same weekday."""
    t = synthetic()
    f = features.build(t, forecast_weather=False)
    demand = t.set_index(["settlement_date", "settlement_period"]).demand_outturn
    d = f[f.settlement_date == "2024-04-08"]  # Monday after Easter Monday (1 Apr); 25 Mar is ordinary
    np.testing.assert_allclose(d.lag_7d * d.level, demand["2024-03-25"])
    np.testing.assert_allclose(d.base_4w * d.level, (demand["2024-03-25"] + demand["2024-03-18"] + demand["2024-03-11"]) / 3)
    np.testing.assert_allclose(d.last_week, demand["2024-04-01"])  # the baseline stays a plain look-back
    tue = f[f.settlement_date == "2024-04-09"]  # its D-1 morning is compared with 25 Mar, not 1 Apr
    np.testing.assert_allclose(tue.morning_change, demand["2024-04-08"][:16].mean() / demand["2024-03-25"][:16].mean())


def test_quantiles_ordered_and_cover():
    t = synthetic(200)
    f = features.build(t, forecast_weather=False).dropna(subset=features.FEATURES + ["ratio"])
    train, test = f[f.date < "2024-06-01"], f[f.date >= "2024-06-01"]
    pred = quantile_lgbm.predict(quantile_lgbm.fit(train[features.FEATURES], train.ratio), test[features.FEATURES], test.level)
    assert (pred.diff(axis=1).iloc[:, 1:] >= 0).all().all()
    inside = ((test.y >= pred.q05) & (test.y <= pred.q95)).mean()
    assert 0.75 < inside <= 1.0


def test_pinball():
    y = np.array([10.0, 10.0])
    assert pinball(y, np.array([8.0, 12.0]), 0.9) == (0.9 * 2 + 0.1 * 2) / 2
