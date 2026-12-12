import datetime as dt

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from wattif import ledger
from wattif.live import UK

APP = "../app/streamlit_app.py"  # AppTest resolves it against this file


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A throwaway log holding one live recommendation for tomorrow."""
    monkeypatch.setattr(ledger, "DB", tmp_path / "ledger.db")
    date = (dt.datetime.now(UK).date() + dt.timedelta(days=1)).isoformat()
    con = ledger.connect(ledger.DB)
    ledger.record_decisions(con, pd.DataFrame({
        "settlement_date": date, "settlement_period": range(1, 49), "cq10": 27000.0, "cq50": 30000.0,
        "cq90": 33000.0, "wattif_p75": 30400.0}), "abc1234", "live")
    yield con
    con.close()


def save(at):
    next(b for b in at.button if b.label == "Save decision").click().run()
    assert not at.exception


def test_accept(db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and "Buy 36,480 MWh" in at.subheader[0].value
    save(at)
    assert "name" in at.error[0].value and ledger.read_log(db).action.isna().all()
    at.text_input[0].input("Sam").run()
    save(at)
    assert (ledger.read_log(db).action == "accepted").all()


def test_change_one_block(db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Accept, but change one block").run()
    at.text_input[0].input("cold snap").run()
    at.text_input[1].input("Sam").run()
    save(at)
    r = ledger.read_log(db)
    assert r.period[r.action == "overridden"].tolist() == list(range(33, 39))  # 16:00 to 19:00
    assert r.bought_q[32] == pytest.approx(760 * 1.05)


def test_empty_log(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "DB", tmp_path / "ledger.db")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and "No live recommendation" in at.info[0].value
