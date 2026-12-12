import json

import numpy as np
import pandas as pd
import pytest

from wattif import evidence, site
from wattif.ingest import places


def test_gaps_become_null():
    assert site.gw([31440, np.nan]) == [31.4, None]


@pytest.mark.skipif(not evidence.OUT.exists() or not any(places.FUEL_DIR.iterdir()), reason="needs the built data")
def test_a_day_matches_the_tested_results(tmp_path, monkeypatch):
    """write_day itself stops if the plan differs from the tested one; this checks the rest of the file."""
    monkeypatch.setattr(site, "SITE", tmp_path)
    site.load_worker()
    site.write_day("2026-12-09")
    day = json.loads((tmp_path / "2026-12-09.json").read_text())
    r = pd.read_parquet(evidence.OUT).query("settlement_date == '2026-12-09'")
    assert day["used"] == site.gw(r.y)
    assert len(day["times"]) == len(day["what"]["real"]["plan"]) == 48
    assert day["what"]["cold"]["total"] > day["what"]["real"]["total"]  # a colder December day uses more
