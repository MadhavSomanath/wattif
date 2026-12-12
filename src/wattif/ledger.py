"""Phase 7: the decision log. One row per half-hour: what WattIf recommended, what the analyst did,
and what it cost once prices settled.

Append-only: recommendation, action and outcome are three tables, each written once, and the database
refuses updates and deletes. The view `log` joins them and computes the pounds, so a stored cost can
never disagree with the figures behind it.

Units: everything is MWh per half-hour for the supplier (national MW x 0.5 h x market share).
Stand-ins: national demand for the supplier's portfolio; APX MID for the day-ahead price.
"""
import datetime as dt
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pandas as pd

from .decide import SHARE, choose
from .ingest.fetch import DATA
from .simulate import load

DB = DATA / "ledger.db"
DOC = Path("docs/decision-log.md")
MODEL_FILES = [f"src/wattif/{f}" for f in ("features.py", "models", "backtest.py", "simulate.py", "decide.py")]

# shortcut: one action and one outcome per decision, first one kept. Add a version column if analysts
# need to change their mind before the auction, or if Elexon's later settlement runs matter.
SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    decision_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('live', 'replay')),
    target_date TEXT NOT NULL, period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 50),
    model_version TEXT NOT NULL, market_share REAL NOT NULL,
    forecast_p10 REAL NOT NULL, forecast_p50 REAL NOT NULL, forecast_p90 REAL NOT NULL,
    recommended_q REAL NOT NULL CHECK (recommended_q >= 0),
    UNIQUE (mode, model_version, target_date, period));
CREATE TABLE IF NOT EXISTS actions (
    decision_id TEXT PRIMARY KEY REFERENCES decisions, acted_at TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('accepted', 'overridden', 'skipped')),
    override_q REAL, override_reason TEXT, approver TEXT NOT NULL CHECK (trim(approver) <> ''),
    CHECK (CASE WHEN action = 'overridden'
        THEN override_q IS NOT NULL AND override_q >= 0 AND trim(coalesce(override_reason, '')) <> ''
        ELSE override_q IS NULL AND override_reason IS NULL END));
CREATE TABLE IF NOT EXISTS outcomes (
    decision_id TEXT PRIMARY KEY REFERENCES decisions, recorded_at TEXT NOT NULL,
    outcome_demand REAL NOT NULL, outcome_price REAL NOT NULL, mid_price REAL NOT NULL,
    neso_q REAL NOT NULL);  -- NESO publishes about 09:33, after the decision, so it belongs here
CREATE TRIGGER IF NOT EXISTS action_before_outcome BEFORE INSERT ON actions
    WHEN EXISTS (SELECT 1 FROM outcomes WHERE decision_id = NEW.decision_id)
    BEGIN SELECT RAISE(ABORT, 'outcome already known: too late to record an action'); END;
CREATE VIEW IF NOT EXISTS log AS
    SELECT *, (outcome_price - mid_price) * (outcome_demand - bought_q) AS cost_vs_perfect,
        (outcome_price - mid_price) * (neso_q - bought_q) AS cost_vs_neso,
        (outcome_price - mid_price) * (outcome_demand - recommended_q) AS cost_if_accepted
    FROM (SELECT d.*, a.acted_at, a.action, a.override_q, a.override_reason, a.approver,
            -- skipped: bought outside WattIf, so the purchase and its cost are unknown
            CASE a.action WHEN 'accepted' THEN d.recommended_q WHEN 'overridden' THEN a.override_q END AS bought_q,
            o.recorded_at, o.outcome_demand, o.outcome_price, o.mid_price, o.neso_q
        FROM decisions d LEFT JOIN actions a USING (decision_id) LEFT JOIN outcomes o USING (decision_id));
""" + "".join(f"""
CREATE TRIGGER IF NOT EXISTS {t}_no_{op} BEFORE {op} ON {t}
    BEGIN SELECT RAISE(ABORT, 'the decision log is append-only'); END;""" for t in ("decisions", "actions", "outcomes")
              for op in ("UPDATE", "DELETE"))


def connect(path: Path | str = DB) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA recursive_triggers = ON")  # so INSERT OR REPLACE cannot delete a row silently
    con.executescript(SCHEMA)
    return con


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _insert(con: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    """All rows or none."""
    sql = f"INSERT INTO {table} ({', '.join(df.columns)}) VALUES ({', '.join('?' * df.shape[1])})"
    with con:
        con.executemany(sql, df.astype(object).itertuples(index=False, name=None))


def model_version() -> str:
    """Last commit that touched the model code, so a version can be looked up in git."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args, "--", *MODEL_FILES], capture_output=True, text=True, check=True).stdout.strip()
    if git("status", "--porcelain"):
        raise SystemExit("Model code has uncommitted changes: commit first, so each logged decision points at real code.")
    return git("log", "-1", "--format=%h")


def record_decisions(con: sqlite3.Connection, q: pd.DataFrame, version: str, mode: str, share: float = SHARE) -> pd.Series:
    """q: settlement_date, settlement_period, cq10, cq50, cq90, wattif_p75 in national MW. Returns the ids."""
    mwh = 0.5 * share
    ids = mode + "-" + version + "-" + q.settlement_date + "-" + q.settlement_period.astype(str).str.zfill(2)
    _insert(con, "decisions", pd.DataFrame({
        "decision_id": ids, "created_at": _now(), "mode": mode, "target_date": q.settlement_date,
        "period": q.settlement_period, "model_version": version, "market_share": share,
        "forecast_p10": q.cq10 * mwh, "forecast_p50": q.cq50 * mwh, "forecast_p90": q.cq90 * mwh,
        "recommended_q": q.wattif_p75 * mwh}))
    return ids


def record_actions(con: sqlite3.Connection, ids, action: str, approver: str,
                   override_q: float | None = None, override_reason: str | None = None) -> None:
    _insert(con, "actions", pd.DataFrame([(i, _now(), action, override_q, override_reason, approver) for i in ids], dtype=object,
                                         columns=["decision_id", "acted_at", "action", "override_q", "override_reason", "approver"]))


def record_day(con: sqlite3.Connection, day: pd.DataFrame, approver: str, periods=(), change: float = 0.0,
               reason: str | None = None) -> None:
    """Accept a whole day (rows of the log), except `periods`, whose purchase moves by `change` (0.05 = 5% more)."""
    over = day.period.isin(list(periods))
    _insert(con, "actions", pd.DataFrame({
        "decision_id": day.decision_id, "acted_at": _now(), "action": over.map({True: "overridden", False: "accepted"}),
        "override_q": (day.recommended_q * (1 + change)).astype(object).where(over, None),
        "override_reason": pd.Series(reason, index=day.index, dtype=object).where(over, None), "approver": approver}))


def record_outcomes(con: sqlite3.Connection, t: pd.DataFrame) -> int:
    """Fill in every decision still without an outcome, from the half-hourly table. Returns how many."""
    due = pd.read_sql("""SELECT decision_id, target_date AS settlement_date, period AS settlement_period, market_share
                         FROM decisions WHERE decision_id NOT IN (SELECT decision_id FROM outcomes)""", con)
    m = due.merge(t[["settlement_date", "settlement_period", "demand_outturn", "system_price", "mid_price", "neso_forecast"]],
                  on=["settlement_date", "settlement_period"]).dropna()
    mwh = 0.5 * m.market_share
    _insert(con, "outcomes", pd.DataFrame({
        "decision_id": m.decision_id, "recorded_at": _now(), "outcome_demand": m.demand_outturn * mwh,
        "outcome_price": m.system_price, "mid_price": m.mid_price, "neso_q": m.neso_forecast * mwh}))
    return len(m)


def read_log(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql("SELECT * FROM log ORDER BY target_date, period, created_at", con)


def replay(con: sqlite3.Connection, version: str) -> None:
    """Every backtest day through the log, as if each recommendation had been accepted."""
    if con.execute("SELECT 1 FROM decisions WHERE mode = 'replay' AND model_version = ? LIMIT 1", (version,)).fetchone():
        print(f"model {version} is already replayed; filling in any new outcomes only")
        return
    # shortcut: trusts that backtest.parquet was made by this version's code; re-run wattif-backtest after model changes.
    sim, days = load(), []
    for date in sim.bt.settlement_date.unique():
        day, demand, spread = sim.day(date)
        days.append(day.assign(wattif_p75=choose(day, demand, spread)["wattif_p75"]))
    ids = record_decisions(con, pd.concat(days, ignore_index=True), version, "replay")
    record_actions(con, ids, "accepted", "replay (no person)")


def summary(log: pd.DataFrame) -> dict[str, float]:
    """Override rate over decisions someone acted on; pounds over settled decisions with a known purchase."""
    acted, paid = log[log.action.notna()], log[log.cost_vs_perfect.notna()]
    over = paid[paid.action == "overridden"]
    return {
        "decisions": len(log), "acted": len(acted), "settled": int(log.outcome_price.notna().sum()),
        "override_rate": (acted.action == "overridden").mean(), "skip_rate": (acted.action == "skipped").mean(),
        "cost_vs_perfect": paid.cost_vs_perfect.sum(), "cost_vs_neso": paid.cost_vs_neso.sum(),
        "overrides_saved": (over.cost_if_accepted - over.cost_vs_perfect).sum(),
    }


def report(log: pd.DataFrame, version: str) -> str:
    s = summary(log)
    gaps = log[log.outcome_price.isna()].groupby("target_date").size()
    days = log.target_date.nunique()
    return "\n".join([
        "# Phase 7: decision log", "",
        f"Generated by `uv run wattif-log`. The log is `{DB}` (SQLite, not in git).", "",
        "Supplier = 5% of national demand (stand-in for a real portfolio). Day-ahead price = APX MID (stand-in for the auction price).", "",
        "## Replay of the backtest", "",
        f"Model version `{version}`, {log.target_date.min()} to {log.target_date.max()}. Nobody approved these decisions at the time: "
        "each one is logged as accepted, by `replay (no person)`, with the time it was really written. "
        "So the 0% override rate below shows the sum works, not how analysts behave.", "",
        "| | |", "|---|---|",
        f"| Decisions (half-hours) | {s['decisions']:,} |",
        f"| Days | {days:,} |",
        f"| Days with every field filled | {days - len(gaps):,} |",
        f"| Half-hours without an outcome | {int(gaps.sum()):,} |",
        f"| Override rate | {s['override_rate']:.0%} |",
        f"| Cost against perfect foresight | £{s['cost_vs_perfect'] / 1e6:.2f}m |",
        f"| Cost against buying NESO's forecast (positive = WattIf cost more) | £{s['cost_vs_neso'] / 1e6:.2f}m |", "",
        "Days with gaps (a source price, demand or NESO figure is missing): "
        + (", ".join(f"{d} ({n})" for d, n in gaps.items()) or "none") + ".", "",
        "## What is stored", "",
        "All quantities are MWh per half-hour for the supplier.", "",
        "| Step | Fields | Written |", "|---|---|---|",
        "| Recommendation | `decision_id`, `created_at`, `mode`, `target_date`, `period`, `model_version`, `market_share`, `forecast_p10`, `forecast_p50`, `forecast_p90`, `recommended_q` | When WattIf decides |",
        "| Action | `action` (accepted, overridden, skipped), `override_q`, `override_reason`, `approver`, `acted_at` | When the analyst acts |",
        "| Outcome | `outcome_demand`, `outcome_price`, `mid_price`, `neso_q`, `recorded_at` | Once prices settle |",
        "| Computed | `bought_q`, `cost_vs_perfect`, `cost_vs_neso`, `cost_if_accepted` | On reading |", "",
        "## Rules the database enforces", "",
        "- No row can be changed or deleted.",
        "- An override needs a quantity and a reason; every action needs an approver.",
        "- An action cannot be logged once the outcome is known.",
        "- A skipped decision has no cost: the purchase was made outside WattIf, so it is unknown.",
        "- `model_version` is the last commit that touched the model code. Uncommitted model changes stop the replay.", "",
        "`cost_if_accepted` is kept beside the real cost, so the log can show whether overrides saved or lost money.",
    ]) + "\n"


def main() -> None:
    version = model_version()
    with closing(connect()) as con:
        replay(con, version)
        n = record_outcomes(con, pd.read_parquet(DATA / "processed" / "halfhourly.parquet"))
        log = read_log(con)
    log = log[(log["mode"] == "replay") & (log.model_version == version)]
    DOC.write_text(report(log, version))
    print(f"{n:,} outcomes filled in; wrote {DB} and {DOC}")


if __name__ == "__main__":
    main()
