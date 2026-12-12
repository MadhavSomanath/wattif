"""Phase 8: tomorrow's recommendation, written to the decision log as a live decision.

Same steps as the backtest, for one day that has not happened: this month's model, calibrated ranges,
1,000 tomorrows, lowest P75 cost. tests/test_live.py checks it gives the backtest's numbers for a past
day when everything unknown at 09:00 on D-1 is blanked out.

Run between 08:00 UK (when demand up to 08:00 is published) and the 09:00 decision.
"""
import datetime as dt
from contextlib import closing
from zoneinfo import ZoneInfo

import pandas as pd

from . import features, ledger
from .backtest import TRAIN_START, calibrate
from .decide import SHARE, choose
from .ingest import pull
from .ingest.fetch import DATA
from .models import quantile_lgbm
from .simulate import CQ, Simulator
from .table import build

UK = ZoneInfo("Europe/London")
STALE_DAYS = 7  # how far behind the calibration window the backtest may be


class NotReady(Exception):
    """Something the forecast needs is not published or not up to date."""


def check_ready(t: pd.DataFrame, bt: pd.DataFrame, date: str) -> None:
    d = pd.Timestamp(date)
    day = t[t.settlement_date == date]
    if day.empty or day[[f"{w}_d2" for w in features.WEATHER]].isna().any(axis=None):
        raise NotReady(f"The weather forecast for {date} is incomplete.")
    for back, name in [(1, "today"), (2, "yesterday")]:
        known = t[t.settlement_date == str((d - pd.Timedelta(days=back)).date())]
        if back == 1:
            known = known[known.settlement_period <= features.MORNING_PERIODS]
        missing = int(known.demand_outturn.isna().sum())
        if missing or known.empty:
            raise NotReady(f"Demand for {name} is missing {missing} of {len(known)} half-hours needed. "
                           "This morning's figures reach 08:00 at 08:00 UK.")
    cutoff = d.to_period("M").start_time - pd.Timedelta(days=1)
    last = pd.Timestamp(bt.settlement_date.max())
    if last < cutoff - pd.Timedelta(days=STALE_DAYS):
        raise NotReady(f"The backtest stops at {last.date()}, too old to calibrate {date}. "
                       "Run wattif-build and wattif-backtest.")


def forecast(t: pd.DataFrame, bt: pd.DataFrame, date: str) -> pd.DataFrame:
    """Calibrated quantiles for `date`, one row per half-hour, in the backtest's format.

    shortcut: trains from scratch on every run (about 30 s); save the month's model if it runs more than daily.
    """
    d = pd.Timestamp(date)
    month = d.to_period("M").start_time
    actual = features.build(t, forecast_weather=False)
    # same training rows as backtest.run: up to the day before the month's first decision
    ok = actual[features.FEATURES].notna().all(axis=1) & actual["ratio"].notna()
    train = actual[ok & (actual["date"] >= TRAIN_START) & (actual["date"] < month - pd.Timedelta(days=1))]
    models = quantile_lgbm.fit(train[features.FEATURES], train["ratio"])
    f = features.build(t, forecast_weather=True)
    rows = f[f["date"] == d]
    new = pd.concat([rows[["settlement_date", "settlement_period"]],
                     quantile_lgbm.predict(models, rows[features.FEATURES], rows["level"])], axis=1).assign(weather="forecast")
    past = bt[(bt.weather == "near_perfect") & (bt.settlement_date < date)].drop(columns=CQ)
    both = calibrate(pd.concat([past[pd.to_datetime(past.settlement_date) >= month - pd.Timedelta(days=120)], new],
                               ignore_index=True))
    return both[both.weather == "forecast"].reset_index(drop=True)


def recommend(t: pd.DataFrame, bt: pd.DataFrame, date: str) -> pd.DataFrame:
    """The forecast plus the purchase WattIf recommends (`wattif_p75`), in national MW."""
    check_ready(t, bt, date)
    day = forecast(t, bt, date)
    past = bt[(bt.weather == "near_perfect") & (bt.settlement_date < date)]
    rows, demand, spread = Simulator(pd.concat([past, day], ignore_index=True), t).day(date)
    return rows.assign(wattif_p75=choose(rows, demand, spread)["wattif_p75"])


def main() -> None:
    now = dt.datetime.now(UK)
    date = (now.date() + dt.timedelta(days=1)).isoformat()
    with closing(ledger.connect()) as con:
        if con.execute("SELECT 1 FROM decisions WHERE mode = 'live' AND target_date = ? LIMIT 1", (date,)).fetchone():
            raise SystemExit(f"{date} already has a live recommendation in the log; nothing changed.")
        version = ledger.model_version()
        pull.main()
        t, _ = build(end=date)
        try:
            q = recommend(t, pd.read_parquet(DATA / "processed" / "backtest.parquet"), date)
        except NotReady as e:
            raise SystemExit(f"No recommendation for {date}: {e}")
        ledger.record_decisions(con, q, version, "live")
        log = ledger.read_log(con)
    log = log[(log["mode"] == "live") & (log.target_date == date)]
    made = dt.datetime.now(UK)
    print(f"\nTomorrow, {date}: buy {log.recommended_q.sum():,.0f} MWh in total "
          f"(middle forecast {log.forecast_p50.sum():,.0f} MWh), at a {SHARE:.0%} share of national demand.")
    print(f"Logged {len(log)} half-hours at {made:%H:%M} UK, {'before' if made.hour < 9 else 'AFTER'} the 09:00 decision time.\n")
    print(log[["period", "forecast_p10", "forecast_p50", "forecast_p90", "recommended_q"]].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
