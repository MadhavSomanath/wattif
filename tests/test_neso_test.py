import numpy as np
import pandas as pd

from wattif import neso_test as N
from wattif.ingest.fetch import DATA


def test_blend_weight_finds_the_better_mix():
    y = np.full(100, 1000.0)
    assert N.blend_weight(y, y + 300, y) == 0  # WattIf adds nothing
    assert N.blend_weight(y, y - 100, y + 100) == 0.5  # opposite misses cancel


def test_pass_mark():
    d = pd.Series(pd.date_range("2024-06-01", "2026-06-01").astype(str))
    r = pd.DataFrame({"settlement_date": d, "y": 1000.0, "neso": 1030.0, "better": 1020.0, "barely": 1029.5})
    assert N.passes(r, "better") and not N.passes(r, "barely")
    r.loc[r.settlement_date < "2025", "better"] = 1040.0  # worse in one year
    assert not N.passes(r, "better")


def test_inputs_use_nothing_published_after_the_decision():
    """Blank everything unknown at 09:33 on D-1; the inputs for D must not move."""
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    t = t[t.settlement_date >= "2026-09-01"].reset_index(drop=True)
    day, before = "2026-12-09", "2026-12-08"
    cut = t.copy()
    unknown = (cut.settlement_date >= day) | ((cut.settlement_date == before) & (cut.settlement_period > 16))
    cut.loc[unknown, ["demand_outturn", "nd"]] = np.nan
    cut.loc[cut.settlement_date > day, "neso_forecast"] = np.nan
    pick = lambda x: N.inputs(x)[lambda f: f.settlement_date == day][N.INPUTS].reset_index(drop=True)
    pd.testing.assert_frame_equal(pick(t), pick(cut))
