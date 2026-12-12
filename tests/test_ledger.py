import sqlite3

import pandas as pd
import pytest

from wattif import ledger as L


@pytest.fixture
def log():
    con = L.connect(":memory:")
    q = pd.DataFrame({"settlement_date": "2026-01-05", "settlement_period": [1, 2, 3, 4],
                      "cq10": 900.0, "cq50": 1000.0, "cq90": 1100.0, "wattif_p75": 1040.0})
    ids = L.record_decisions(con, q, "abc1234", "live", share=0.1)  # 1,040 MW national -> 52 MWh
    yield con, list(ids)
    con.close()


ACTUALS = pd.DataFrame({"settlement_date": "2026-01-05", "settlement_period": [1, 2, 3, 4],
                        "demand_outturn": 1200.0, "system_price": 150.0, "mid_price": 100.0,
                        "neso_forecast": 1100.0})  # 60 MWh used, spread £50, NESO 55 MWh


def test_costs_and_override_rate(log):
    con, ids = log
    L.record_actions(con, ids[:1], "accepted", "analyst")
    L.record_actions(con, ids[1:2], "overridden", "analyst", 58.0, "cold snap")
    L.record_actions(con, ids[2:3], "skipped", "analyst")
    assert L.record_outcomes(con, ACTUALS) == 4
    assert L.record_outcomes(con, ACTUALS) == 0  # running it again adds nothing
    r = L.read_log(con)
    assert r.cost_vs_perfect[:2].tolist() == pytest.approx([50 * (60 - 52), 50 * (60 - 58)])
    assert r.cost_vs_neso[:2].tolist() == pytest.approx([50 * (55 - 52), 50 * (55 - 58)])
    assert r.cost_vs_perfect[2:].isna().all()  # skipped, and never acted on: purchase unknown
    s = L.summary(r)
    assert s["override_rate"] == pytest.approx(1 / 3) and s["acted"] == 3
    assert s["overrides_saved"] == pytest.approx(50 * (58 - 52))


def test_outcome_waits_for_every_figure(log):
    con, _ = log
    assert L.record_outcomes(con, ACTUALS.assign(mid_price=[100.0, None, 100.0, 100.0])) == 3


@pytest.mark.parametrize("sql", ["UPDATE decisions SET recommended_q = 1", "DELETE FROM decisions",
                                 "INSERT OR REPLACE INTO decisions SELECT * FROM decisions",
                                 "UPDATE actions SET approver = 'x'", "DELETE FROM actions",
                                 "UPDATE outcomes SET outcome_price = 0", "DELETE FROM outcomes"])
def test_append_only(log, sql):
    con, ids = log
    L.record_actions(con, ids, "accepted", "analyst")
    L.record_outcomes(con, ACTUALS)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        con.execute(sql)


@pytest.mark.parametrize("args", [("overridden", "analyst"), ("overridden", "analyst", 50.0),
                                  ("overridden", "analyst", 50.0, " "), ("overridden", "analyst", -1.0, "why"),
                                  ("accepted", "analyst", 50.0, "why"), ("accepted", ""), ("maybe", "analyst")])
def test_bad_actions_refused(log, args):
    con, ids = log
    with pytest.raises(sqlite3.IntegrityError):
        L.record_actions(con, ids[:1], *args)


def test_no_action_after_outcome(log):
    con, ids = log
    L.record_outcomes(con, ACTUALS)
    with pytest.raises(sqlite3.IntegrityError, match="too late"):
        L.record_actions(con, ids[:1], "accepted", "analyst")


def test_accept_day_with_one_block_changed(log):
    con, ids = log
    L.record_day(con, L.read_log(con), "analyst", periods=[2, 3], change=0.1, reason="cold snap")
    r = L.read_log(con)
    assert r.action.tolist() == ["accepted", "overridden", "overridden", "accepted"]
    assert r.bought_q.tolist() == pytest.approx([52, 57.2, 57.2, 52])


def test_override_without_reason_saves_nothing(log):
    con, _ = log
    with pytest.raises(sqlite3.IntegrityError):
        L.record_day(con, L.read_log(con), "analyst", periods=[4], change=0.1, reason="")
    assert L.read_log(con).action.isna().all()  # not even the accepted half-hours
