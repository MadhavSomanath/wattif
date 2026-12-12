import datetime as dt

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from wattif import ledger, live
from wattif.ingest.fetch import DATA

PAGES = "../app/"  # AppTest resolves it against this file
FILES = [DATA / "processed" / f for f in ("halfhourly.parquet", "backtest.parquet", "scorecard.parquet", "blend.parquet")]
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
        "cq90": 33000.0, "wattif_p75": 30400.0}), "abc1234-blend", "live")
    yield con
    con.close()


def run(page="decide"):
    at = AppTest.from_file(f"{PAGES}{page}.py", default_timeout=120).run()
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
    assert at.metric[0].value == "36,480 MWh"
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
    assert "Test only:" in said(at) and "real amount is still 36,480 MWh" in said(at)
    assert at.metric[0].value == "36,480 MWh"
    click(at, "Reset")
    assert "Test only:" not in said(at)


def test_shows_an_example_day_before_any_live_run(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "DB", tmp_path / "ledger.db")
    at = run()
    assert "example day" in at.info[0].value and "can't be decided" in said(at)


def test_track_record_is_honest_about_neso(db):
    words = said(run("track_record"))
    assert "WattIf was closer than NESO" in words and "too close to call" in words


def metrics(at):
    return {m.label: m.value for m in at.metric}


def test_overview_waiting_then_decided(db):
    at = run("overview")
    assert metrics(at)["WattIf recommends"] == "36,480 MWh"
    assert metrics(at)["Changed by people"] == "None yet"
    assert "Awaiting decision" in said(at)
    ledger.record_day(db, ledger.read_log(db), "Sam", periods=range(33, 39), change=0.05, reason="cold snap")
    at = run("overview")
    assert metrics(at)["Buying"] == "36,708 MWh"  # 36,480 + 5% of 6 x 760
    assert metrics(at)["Changed by people"] == "1 of 1 days"
    assert "Decided by Sam" in said(at) and "cold snap" in said(at)


def test_app_opens_on_the_overview(db):
    at = run("streamlit_app")
    assert at.metric[0].label == "WattIf recommends"


def test_decide_shows_both_forecasts_or_says_neso_is_missing(db, tmp_path, monkeypatch):
    at = run()
    assert {"NESO", "WattIf alone"} <= metrics(at).keys() and "NESO not included" not in said(at)
    next(t for t in at.toggle if t.key == "parts").set_value(True).run()
    assert not at.exception
    day = ledger.read_log(db)
    monkeypatch.setattr(ledger, "DB", tmp_path / "alone.db")
    con = ledger.connect(ledger.DB)
    ledger.record_decisions(con, pd.DataFrame({
        "settlement_date": day.target_date, "settlement_period": day.period, "cq10": 27000.0, "cq50": 30000.0,
        "cq90": 33000.0, "wattif_p75": 30400.0}), "abc1234", "live")
    con.close()
    assert "NESO not included" in said(run())
    assert "NESO's forecast not included" in said(run("overview"))
