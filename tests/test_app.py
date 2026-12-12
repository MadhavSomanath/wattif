import datetime as dt

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from wattif import ledger, live
from wattif.ingest.fetch import DATA

APP = "../app/streamlit_app.py"  # AppTest resolves it against this file
FILES = [DATA / "processed" / f for f in ("halfhourly.parquet", "backtest.parquet", "scorecard.parquet")]
pytestmark = pytest.mark.skipif(not all(f.exists() for f in FILES), reason="needs the built table and backtest")


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A throwaway log with one live recommendation, seen from the day before: a past day stands in for tomorrow."""
    date = sorted(pd.read_parquet(FILES[1], columns=["settlement_date"]).settlement_date.unique())[-2]
    monkeypatch.setattr(ledger, "DB", tmp_path / "ledger.db")
    monkeypatch.setattr(live, "TABLE", FILES[0])
    monkeypatch.setattr(live, "uk_today", lambda: dt.date.fromisoformat(date) - dt.timedelta(days=1))
    con = ledger.connect(ledger.DB)
    ledger.record_decisions(con, pd.DataFrame({
        "settlement_date": date, "settlement_period": range(1, 49), "cq10": 27000.0, "cq50": 30000.0,
        "cq90": 33000.0, "wattif_p75": 30400.0}), "abc1234", "live")
    yield con
    con.close()


def run():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def text(at, label):
    return next(t for t in at.text_input if t.label == label)


def said(at):
    return " ".join(m.value for m in [*at.markdown, *at.caption])


def test_accept(db):
    at = run()
    assert "recommends buying 36,480 MWh" in said(at)
    click(at, "Save decision")
    assert "name" in at.error[0].value and ledger.read_log(db).action.isna().all()
    text(at, "Your name").input("Sam").run()
    click(at, "Save decision")
    assert (ledger.read_log(db).action == "accepted").all()


def test_change_one_block(db):
    at = run()
    at.radio[0].set_value("Accept, but change one block").run()
    text(at, "Why?").input("cold snap").run()
    text(at, "Your name").input("Sam").run()
    click(at, "Save decision")
    r = ledger.read_log(db)
    assert r.period[r.action == "overridden"].tolist() == list(range(33, 39))  # 16:00 to 19:00
    assert r.bought_q[32] == pytest.approx(760 * 1.05)


def test_what_if_leaves_the_real_decision_alone(db):
    at = run()
    click(at, "Cold snap")
    assert "With this weather" in said(at) and " more**" in said(at)
    assert "recommends buying 36,480 MWh" in said(at)
    click(at, "Reset")
    assert "With this weather" not in said(at)


def test_shows_an_example_day_before_any_live_run(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "DB", tmp_path / "ledger.db")
    at = run()
    assert "example day" in at.info[0].value and "Your decision" not in said(at)


def test_track_record_is_honest_about_neso(db):
    words = said(run())
    assert "NESO, the grid operator, is more accurate" in words
    assert "too close to call" in words and "use NESO's" in words
