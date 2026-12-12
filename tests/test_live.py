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
    got = live.recommend(seen, bt, date)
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
