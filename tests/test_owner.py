"""Phase 5 owner tests: does the trained model behave the way a grid analyst expects?

These run on the real half-hourly table (data/ is not in git), so they skip on a fresh checkout:
run `uv run wattif-pull && uv run wattif-build` first. Pitfall P11 (no future leakage) is covered
in test_model.py on synthetic data.
"""
import numpy as np
import pandas as pd
import pytest

from wattif import features
from wattif.ingest.fetch import DATA
from wattif.models import quantile_lgbm
from wattif.simulate import ALPHAS, pit, quantile_at

TABLE = DATA / "processed" / "halfhourly.parquet"
pytestmark = pytest.mark.skipif(not TABLE.exists(), reason="needs the real table (wattif-build)")
TRAIN = ("2021-01-01", "2024-12-31")
TEST = ("2025-01-01", "2025-12-31")


@pytest.fixture(scope="module")
def world():
    t = pd.read_parquet(TABLE)
    f = features.build(t, forecast_weather=False)
    ok = f[features.FEATURES].notna().all(axis=1) & f.ratio.notna()
    train = f[ok & f.date.between(*TRAIN)]
    models = quantile_lgbm.fit(train[features.FEATURES], train.ratio)
    # as in the backtest, a forecast needs only the level; LightGBM handles missing inputs
    # (periods 49-50 on October clock-change days have no same-period lag)
    test = f[f.level.notna() & f.y.notna() & f.date.between(*TEST)].copy()

    def p50(rows: pd.DataFrame) -> np.ndarray:
        return quantile_lgbm.predict(models, rows[features.FEATURES], rows.level).q50.to_numpy()

    test["p50"] = p50(test)
    return test, p50


def test_demand_never_negative(world):
    test, p50 = world
    assert test.p50.notna().all() and (test.p50 > 0).all()
    extreme = test.assign(temp_c=40.0, temp_day_mean=35.0, solar_wm2=1000.0, cloud_cover=0.0, wind_kmh=80.0)
    assert (p50(extreme) > 0).all()
    q = np.array([[100.0, 200, 300, 400, 500, 600, 700]])  # steep low tail would extrapolate below 0
    assert (quantile_at(q, np.array([[0.0001]])) >= 0).all()


def test_weekend_lower_than_weekday(world):
    test, _ = world
    plain = test[~test.is_bank_holiday_ew.astype(bool) & ~test.is_christmas_period.astype(bool)]
    by_day = plain.groupby("day_of_week").p50.mean()
    assert by_day[[5, 6]].max() < by_day[[0, 1, 2, 3, 4]].min() * 0.95


def test_bank_holiday_lower(world):
    test, p50 = world
    weekday = test[(test.day_of_week < 5) & ~test.is_bank_holiday_ew.astype(bool)]
    assert p50(weekday.assign(is_bank_holiday_ew=True)).mean() < weekday.p50.mean() * 0.98


def test_christmas_day_low(world):
    test, _ = world
    daily = test.groupby("settlement_date").p50.mean()
    december_plain = daily[(daily.index >= "2025-12-01") & (daily.index <= "2025-12-19")]
    # lower than every ordinary December day, weekends included
    assert daily["2025-12-25"] < december_plain.min()


def test_cold_days_higher(world):
    test, p50 = world
    winter = test[test.date.dt.month.isin([12, 1, 2])]
    colder = winter.assign(temp_c=winter.temp_c - 5, temp_day_mean=winter.temp_day_mean - 5)
    assert p50(colder).mean() > winter.p50.mean() * 1.02


def test_sunny_midday_lower(world):
    test, p50 = world
    midday = test[test.date.dt.month.isin([5, 6, 7]) & test.settlement_period.between(22, 28)]
    sunny = midday.assign(solar_wm2=midday.solar_wm2 + 300, cloud_cover=0.0)
    assert p50(sunny).mean() < midday.p50.mean() * 0.97


def test_clock_change_days_handled(world):
    test, _ = world
    n = test.groupby("settlement_date").settlement_period.agg(["count", "max"])
    assert tuple(n.loc["2025-03-30"]) == (46, 46)
    assert tuple(n.loc["2025-10-26"]) == (50, 50)


def test_pit_inverts_quantile_at():
    q = np.array([[10.0, 12, 15, 20, 25, 28, 30]] * 3)
    u = np.array([[0.02, 0.5, 0.97]])
    y = quantile_at(q, u)[0]
    assert np.allclose(pit(q, y), u[0])
    assert np.allclose(quantile_at(q, ALPHAS[None, :].repeat(3, 0).T[:, :3])[:, 0], q[0])
