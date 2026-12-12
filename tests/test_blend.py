import datetime as dt

import numpy as np
import pandas as pd
import pytest

from wattif import blend, features, live
from wattif.backtest import QCOLS
from wattif.ingest import elexon
from wattif.ingest.fetch import DATA
from wattif.simulate import CQ

FILES = [DATA / "processed" / f for f in ("halfhourly.parquet", "backtest.parquet", "blend.parquet")]
built = pytest.mark.skipif(not all(f.exists() for f in FILES), reason="needs the built table, backtest and blend")


def test_mix_keeps_the_shape_and_passes_weather_changes_through():
    f = pd.DataFrame({c: [v] for c, v in zip(CQ, [80.0, 85, 95, 100, 105, 115, 120])}).assign(neso_0900=200.0)
    assert blend.mix(f, 0.25)[QCOLS].iloc[0].tolist() == pytest.approx([140, 148.75, 166.25, 175, 183.75, 201.25, 210])
    colder = f.assign(**{c: f[c] * 1.1 for c in CQ})  # WattIf says 10% more: the blend moves by 10%, not a quarter of it
    assert blend.mix(colder, 0.25, real=np.array([100.0])).q50[0] == pytest.approx(175 * 1.1)


@built
def test_live_path_matches_the_past_test():
    """What the morning run would give, with everything unknown at 09:00 blanked, equals the tested row."""
    t, bt, done = (pd.read_parquet(f) for f in FILES)
    date = sorted(done.settlement_date.unique())[-2]
    d1, d2 = (str((pd.Timestamp(date) - pd.Timedelta(days=n)).date()) for n in (1, 2))
    seen = t[t.settlement_date <= date].copy()
    late = (seen.settlement_date == date) | ((seen.settlement_date == d1) & (seen.settlement_period > features.MORNING_PERIODS))
    seen.loc[late, ["demand_outturn", "nd", "neso_forecast"]] = None
    seen.loc[seen.settlement_date >= d1, ["system_price", "mid_price"]] = None
    bt_seen = bt[bt.settlement_date <= d2]
    past = blend.history(bt_seen, seen)
    alone = live.forecast(seen, bt_seen, date, live.month_models(seen, date))
    day = blend.forecast(alone, seen, bt_seen, past, date)
    q, _ = live.decide_day(blend.simulator(live.simulator(seen, bt_seen, date), past, seen), day)
    want = done[done.settlement_date == date]
    for got, col in [("cq10", "cq10"), ("cq50", "cq50"), ("cq90", "cq90"), ("wattif_p75", "buy")]:
        assert q[got].to_numpy() == pytest.approx(want[col].to_numpy()), col
    gap = seen.copy()
    gap.loc[(gap.settlement_date == date) & (gap.settlement_period == 20), "neso_0900"] = None
    assert blend.forecast(alone, gap, bt_seen, past, date) is None


def test_waits_for_neso_then_gives_up(monkeypatch):
    class Clock(dt.datetime):
        minute_now = 44

        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 12, 8, cls.minute_now, tzinfo=tz)

    asked, rows = [], pd.DataFrame({"settlement_date": ["2026-12-13"] * 48})
    monkeypatch.setattr(live.dt, "datetime", Clock)
    monkeypatch.setattr(live.time, "sleep", lambda s: setattr(Clock, "minute_now", Clock.minute_now + 1))
    monkeypatch.setattr(elexon, "pull_neso_forecast", asked.append)
    monkeypatch.setattr(elexon, "load_neso_forecast", lambda: rows if len(asked) >= 2 else rows[:10])
    assert live.wait_for_neso("2026-12-13") and len(asked) == 2
    Clock.minute_now = 50
    monkeypatch.setattr(elexon, "load_neso_forecast", lambda: rows[:10])
    assert not live.wait_for_neso("2026-12-13") and Clock.minute_now == 55


@built
def test_neso_forecast_is_only_what_was_out_by_nine():
    f = elexon.load_neso_forecast()
    assert not f.duplicated(["settlement_date", "settlement_period"]).any()
    table = pd.read_parquet(FILES[0], columns=["settlement_date", "neso_0900", "neso_forecast"])
    both = table[table.settlement_date >= "2024-06"].dropna()
    assert 0.6 < (both.neso_0900 == both.neso_forecast).mean() < 0.8  # nights are updated at 09:16, so not all equal
