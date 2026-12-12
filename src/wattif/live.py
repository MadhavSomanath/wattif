"""Tomorrow's recommendation, written to the decision log as a live decision.

Same steps as the backtest, for one day that has not happened: this month's model, mixed with NESO's
forecast (blend.py), calibrated ranges, 1,000 tomorrows, lowest P75 cost. Without NESO's forecast it is WattIf alone. tests/test_live.py checks it gives the backtest's numbers for a past
day when everything unknown at 09:00 on D-1 is blanked out.

Start between 08:00 UK (when demand up to 08:00 is published) and 08:50. It waits for NESO's forecast, out at
08:45, until 08:55 at the latest.
"""
import copy
import datetime as dt
import pickle
import time
from contextlib import closing
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import blend, features, ledger
from .backtest import TRAIN_START, calibrate
from .decide import SHARE, choose
from .ingest import elexon, pull
from .ingest.calendar import settlement_calendar
from .ingest.fetch import DATA
from .models import quantile_lgbm
from .simulate import CQ, Simulator
from .table import build

UK = ZoneInfo("Europe/London")
HISTORY_DAYS = 70  # enough for every look-back: 28-day level and capacity, 4 weeks back, plus the D-1 morning
TABLE = DATA / "processed" / "live.parquet"  # the table behind the latest live recommendation, for the dashboard
BLENDED = "-blend"  # ends the model version of a recommendation that used NESO's forecast
GIVE_UP = dt.time(8, 55)  # UK; leaves five minutes to decide
STALE_DAYS = 7  # how far behind the calibration window the backtest may be


def uk_today() -> dt.date:
    return dt.datetime.now(UK).date()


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


def month_models(t: pd.DataFrame, date: str) -> dict:
    """The quantile models for `date`'s month, trained on the same rows as backtest.run."""
    month = pd.Timestamp(date).to_period("M").start_time
    f = features.build(t, forecast_weather=False)
    ok = f[features.FEATURES].notna().all(axis=1) & f["ratio"].notna()
    # up to the day before the month's first decision
    train = f[ok & (f["date"] >= TRAIN_START) & (f["date"] < month - pd.Timedelta(days=1))]
    return quantile_lgbm.fit(train[features.FEATURES], train["ratio"])


def saved_models(t: pd.DataFrame, date: str, version: str) -> dict:
    """month_models, trained once per month and model version (about 30 s), then read from disk."""
    path = DATA / "processed" / f"models-{date[:7]}-{version}.pkl"
    if not path.exists():
        path.write_bytes(pickle.dumps(month_models(t, date)))
    return pickle.loads(path.read_bytes())


def forecast(t: pd.DataFrame, bt: pd.DataFrame, date: str, models: dict) -> pd.DataFrame:
    """Calibrated quantiles for `date`, one row per half-hour, in the backtest's format."""
    d = pd.Timestamp(date)
    recent = t[t.settlement_date >= str((d - pd.Timedelta(days=HISTORY_DAYS)).date())].reset_index(drop=True)
    f = features.build(recent, forecast_weather=True)
    rows = f[f["date"] == d]
    new = pd.concat([rows[["settlement_date", "settlement_period"]],
                     quantile_lgbm.predict(models, rows[features.FEATURES], rows["level"])], axis=1).assign(weather="forecast")
    since = str((d.to_period("M").start_time - pd.Timedelta(days=120)).date())
    past = bt[(bt.weather == "near_perfect") & (bt.settlement_date < date) & (bt.settlement_date >= since)].drop(columns=CQ)
    both = calibrate(pd.concat([past, new], ignore_index=True))
    return both[both.weather == "forecast"].reset_index(drop=True)


def simulator(t: pd.DataFrame, bt: pd.DataFrame, date: str) -> Simulator:
    return Simulator(bt[(bt.weather == "near_perfect") & (bt.settlement_date < date)], t)


def decide_day(sim: Simulator, day: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """One day's forecast with the recommended purchase (`wattif_p75`), and its 1,000 demand paths. National MW."""
    sim = copy.copy(sim)
    sim.bt = day
    rows, demand, spread = sim.day(day.settlement_date.iloc[0])
    return rows.assign(wattif_p75=choose(rows, demand, spread)["wattif_p75"]), demand


def what_if(t: pd.DataFrame, date: str, temp: float = 0, sun: float = 0, wind: float = 0) -> pd.DataFrame:
    """The table with `date`'s weather forecast changed: degrees C added, sunshine and wind by a share (0.5 = +50%)."""
    t, rows = t.copy(), t.settlement_date == date
    t.loc[rows, "temp_c_d2"] += temp
    t.loc[rows, "solar_wm2_d2"] *= 1 + sun
    t.loc[rows, "wind_kmh_d2"] *= 1 + wind
    return t


def wait_for_neso(date: str) -> bool:
    """Whether NESO's forecast covers all of `date`, asking again every 20 seconds until GIVE_UP."""
    periods = len(settlement_calendar(date, date))
    while True:
        if (elexon.load_neso_forecast().settlement_date == date).sum() == periods:
            return True
        if dt.datetime.now(UK).time() >= GIVE_UP:
            return False
        print("waiting for NESO's forecast (out at 08:45 UK) ...", flush=True)
        time.sleep(20)
        elexon.pull_neso_forecast(date)


def main() -> None:
    date = (uk_today() + dt.timedelta(days=1)).isoformat()
    with closing(ledger.connect()) as con:
        if con.execute("SELECT 1 FROM decisions WHERE mode = 'live' AND target_date = ? LIMIT 1", (date,)).fetchone():
            raise SystemExit(f"{date} already has a live recommendation in the log; nothing changed.")
        version = ledger.model_version()
        pull.main()
        blended = wait_for_neso(date)
        t, _ = build(end=date)
        try:
            bt = pd.read_parquet(DATA / "processed" / "backtest.parquet")
            check_ready(t, bt, date)
        except NotReady as e:
            raise SystemExit(f"No recommendation for {date}: {e}")
        sim, day = simulator(t, bt, date), forecast(t, bt, date, saved_models(t, date, version))
        if blended:
            past = blend.history(bt, t)
            sim, day = blend.simulator(sim, past, t), blend.forecast(day, t, bt, past, date)
        q, _ = decide_day(sim, day)
        t.to_parquet(TABLE, index=False)
        ledger.record_decisions(con, q, version + BLENDED * blended, "live")
        log = ledger.read_log(con)
    log = log[(log["mode"] == "live") & (log.target_date == date)]
    made = dt.datetime.now(UK)
    print(f"\nTomorrow, {date}: buy {log.recommended_q.sum():,.0f} MWh in total "
          f"(middle forecast {log.forecast_p50.sum():,.0f} MWh), at a {SHARE:.0%} share of national demand.")
    print(f"Made from {1 - q.share.iloc[0]:.0%} NESO and {q.share.iloc[0]:.0%} WattIf." if blended
          else "NESO's forecast was not out in time, so this is WattIf alone, which has been less accurate.")
    print(f"Logged {len(log)} half-hours at {made:%H:%M} UK, {'before' if made.hour < 9 else 'AFTER'} the 09:00 decision time.\n")
    print(log[["period", "forecast_p10", "forecast_p50", "forecast_p90", "recommended_q"]].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
