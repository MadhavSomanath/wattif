import pandas as pd
import pytest

from wattif import features, live
from wattif.decide import choose
from wattif.ingest.fetch import DATA
from wattif.simulate import CQ, Simulator

FILES = [DATA / "processed" / f for f in ("halfhourly.parquet", "backtest.parquet")]
pytestmark = pytest.mark.skipif(not all(f.exists() for f in FILES), reason="needs the built table and backtest")


@pytest.fixture(scope="module")
def past_day():
    """The second-last backtest day (the last one's final half-hour has no weather to interpolate to),
    with everything not yet known at 09:00 on D-1 blanked out."""
    t, bt = (pd.read_parquet(f) for f in FILES)
    date = sorted(bt.settlement_date.unique())[-2]
    d, days = pd.Timestamp(date), pd.to_datetime(t.settlement_date)
    back = lambda n: d - pd.Timedelta(days=n)
    seen = t[days <= d].copy()
    days = days[days <= d]
    later = (days == d) | ((days == back(1)) & (seen.settlement_period > features.MORNING_PERIODS))
    seen.loc[later, ["demand_outturn", "nd", "neso_forecast"]] = None
    seen.loc[days >= back(1), ["system_price", "mid_price"]] = None
    seen.loc[days > back(7), features.WEATHER] = None  # ERA5 lag
    seen.loc[days > back(22), ["embedded_solar_capacity_mw", "embedded_wind_capacity_mw"]] = None
    return t, bt, seen, date


def test_live_matches_backtest(past_day):
    t, bt, seen, date = past_day
    live.check_ready(seen, bt, date)
    got, _ = live.decide_day(live.simulator(seen, bt, date), live.forecast(seen, bt, date, live.month_models(seen, date)))
    day, demand, spread = Simulator(bt, t).day(date)
    pd.testing.assert_frame_equal(got[CQ].reset_index(drop=True), day[CQ].reset_index(drop=True))
    assert got.wattif_p75.to_numpy() == pytest.approx(choose(day, demand, spread)["wattif_p75"])


def test_refuses_when_not_ready(past_day):
    _, bt, seen, date = past_day
    d1 = str((pd.Timestamp(date) - pd.Timedelta(days=1)).date())
    no_morning = seen.copy()
    no_morning.loc[(seen.settlement_date == d1) & (seen.settlement_period >= 14), "demand_outturn"] = None
    with pytest.raises(live.NotReady, match="missing 3 of 16"):
        live.check_ready(no_morning, bt, date)
    with pytest.raises(live.NotReady, match="weather"):
        live.check_ready(seen.assign(temp_c_d2=None), bt, date)
    with pytest.raises(live.NotReady, match="too old"):
        live.check_ready(seen, bt[bt.settlement_date < "2026-10-01"], date)


def test_what_if_moves_demand_the_right_way(past_day):
    t, bt, _, date = past_day
    models = live.month_models(t, date)
    total = lambda **change: live.forecast(live.what_if(t, date, **change), bt, date, models).cq50.sum()
    base = total()
    assert total(temp=-5) > base * 1.02  # winter day: colder means more demand
    assert total(sun=0.5) < base < total(sun=-0.5)  # rooftop solar lowers what the grid must supply
    assert total(wind=0.5) < base < total(wind=-0.5)
