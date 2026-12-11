"""Phase 3: rolling-origin backtest. Train up to the month before, forecast the month, step on.

Each month's model is trained once on actual weather, then used two ways:
- "forecast weather": 2-day-ahead forecasts as inputs, as it would run live. From 2024-03 only,
  when archived forecasts start. This is the headline result.
- "near-perfect weather": actual weather as inputs. Shows how much weather forecast error costs,
  and extends the backtest back to 2022.
"""
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import features
from .ingest.fetch import DATA
from .models import quantile_lgbm
from .models.baselines import baselines

TRAIN_START = "2016-01-01"
TEST_START, FORECAST_WEATHER_START = "2022-01", "2024-03"
OUT = DATA / "processed" / "backtest.parquet"
REPORT = Path("docs/backtest.md")


def run(t: pd.DataFrame) -> pd.DataFrame:
    actual = features.build(t, forecast_weather=False)
    fcst = features.build(t, forecast_weather=True)
    train_ok = actual[features.FEATURES].notna().all(axis=1) & actual["ratio"].notna()
    test_ok = t["demand_outturn"].notna().to_numpy() & actual["level"].notna().to_numpy()
    months = pd.period_range(TEST_START, actual["date"].max(), freq="M")
    out = []
    for m in months:
        t0 = time.time()
        start = m.start_time
        # The last training day is the one before the decision day for the 1st of the month.
        train = actual[train_ok & (actual["date"] >= TRAIN_START) & (actual["date"] < start - pd.Timedelta(days=1))]
        models = quantile_lgbm.fit(train[features.FEATURES], train["ratio"])
        in_month = (actual["date"].dt.to_period("M") == m) & test_ok
        runs = [("near_perfect", actual)]
        if str(m) >= FORECAST_WEATHER_START:
            runs.append(("forecast", fcst))
        for name, f in runs:
            rows = f[in_month]
            pred = quantile_lgbm.predict(models, rows[features.FEATURES], rows["level"])
            out.append(pd.concat([rows[["settlement_date", "settlement_period", "y"]], baselines(rows), pred],
                                 axis=1).assign(weather=name))
        print(f"{m}: trained on {len(train):,} rows in {time.time() - t0:.0f}s", flush=True)
    return pd.concat(out, ignore_index=True)


QCOLS = [f"q{int(a * 100):02d}" for a in quantile_lgbm.QUANTILES]
CAL_DAYS, CAL_MIN_DAYS = 90, 60


def calibrate(p: pd.DataFrame) -> pd.DataFrame:
    """Shift each quantile so it would have been right in the last 90 days (conformal-style).

    For month m, the offsets come from out-of-sample predictions made before m's first decision.
    The near-perfect-weather run supplies the history for both runs: it goes back to 2022, and its
    past days use only past weather, so nothing from the future leaks in. Months with under 60
    days of history are left as they are.
    """
    p = p.copy()
    date = pd.to_datetime(p.settlement_date)
    hist = p[p.weather == "near_perfect"]
    hist_date = pd.to_datetime(hist.settlement_date)
    cal = {f"c{c}": p[c].to_numpy(copy=True) for c in QCOLS}
    for m in date.dt.to_period("M").unique():
        cutoff = m.start_time - pd.Timedelta(days=1)
        h = hist[(hist_date >= cutoff - pd.Timedelta(days=CAL_DAYS)) & (hist_date < cutoff)]
        if h.settlement_date.nunique() < CAL_MIN_DAYS:
            continue
        rows = (date.dt.to_period("M") == m).to_numpy()
        for a, c in zip(quantile_lgbm.QUANTILES, QCOLS):
            offset = np.quantile(h.y / h[c] - 1, a)
            cal[f"c{c}"][rows] = p.loc[rows, c].to_numpy() * (1 + offset)
    out = np.sort(np.column_stack(list(cal.values())), axis=1)
    return p.assign(**{k: out[:, i] for i, k in enumerate(cal)})


def pinball(y: np.ndarray, q: np.ndarray, alpha: float) -> float:
    d = y - q
    return float(np.mean(np.maximum(alpha * d, (alpha - 1) * d)))


def metrics(p: pd.DataFrame) -> pd.DataFrame:
    """MAE and MAPE for every method; pinball loss and interval coverage for WattIf."""
    p = p.dropna(subset=["last_week", "avg_4_weeks", "neso"])
    y = p["y"].to_numpy()
    rows = []
    for name, col in [("Last week", "last_week"), ("4-week average", "avg_4_weeks"),
                      ("NESO day-ahead (published after 09:00)", "neso"), ("WattIf raw (P50)", "q50"),
                      ("WattIf calibrated (P50)", "cq50")]:
        err = np.abs(y - p[col].to_numpy())
        rows.append({"Method": name, "MAE (MW)": err.mean(), "MAPE (%)": 100 * np.mean(err / y)})
    for w, pre in [(rows[-2], ""), (rows[-1], "c")]:
        w["Pinball loss (MW)"] = np.mean([pinball(y, p[pre + c].to_numpy(), a)
                                          for a, c in zip(quantile_lgbm.QUANTILES, QCOLS)])
        w["P10–P90 coverage (%)"] = 100 * np.mean((y >= p[pre + "q10"]) & (y <= p[pre + "q90"]))
        w["P05–P95 coverage (%)"] = 100 * np.mean((y >= p[pre + "q05"]) & (y <= p[pre + "q95"]))
        w["P10–P90 width (MW)"] = float(np.mean(p[pre + "q90"] - p[pre + "q10"]))
    return pd.DataFrame(rows).set_index("Method")


def _table(df: pd.DataFrame) -> str:
    df = df.round(1).astype(object).where(df.notna(), "")
    head = "| " + " | ".join([df.index.name, *df.columns]) + " |"
    sep = "|" + "---|" * (len(df.columns) + 1)
    body = ["| " + " | ".join([i, *[f"{v:,}" if isinstance(v, float) else str(v) for v in r]]) + " |"
            for i, r in zip(df.index, df.to_numpy())]
    return "\n".join([head, sep, *body])


def report(p: pd.DataFrame) -> str:
    fc = p[p.weather == "forecast"]
    lo, hi = fc.settlement_date.min(), fc.settlement_date.max()
    np_same = p[(p.weather == "near_perfect") & p.settlement_date.between(lo, hi)]
    np_early = p[(p.weather == "near_perfect") & (p.settlement_date < lo)]
    by_year = fc.assign(year=fc.settlement_date.str[:4]).groupby("year").apply(
        lambda g: metrics(g).loc[["NESO day-ahead (published after 09:00)", "WattIf calibrated (P50)"], "MAPE (%)"])
    by_year.columns = ["NESO MAPE (%)", "WattIf calibrated P50 MAPE (%)"]
    by_year.index.name = "Year"
    return "\n".join([
        "# Backtest (phase 3)", "",
        "Rolling origin: each month's model is trained on everything up to the day before that month's first "
        "decision, then forecasts the whole month. Target: NESO demand outturn (national demand). "
        f"Training starts {TRAIN_START}. Made by `uv run wattif-backtest`.", "",
        f"## Main result: forecast weather, {lo} to {hi}", "",
        "Inputs are only what is known at 09:00 on D-1, including 2-day-ahead weather forecasts.", "",
        _table(metrics(fc)), "",
        "### By year", "", _table(by_year), "",
        f"## Same window with near-perfect weather", "",
        "Actual weather as inputs. The gap to the table above is the cost of weather forecast error.", "",
        _table(metrics(np_same)), "",
        f"## Earlier window with near-perfect weather, {np_early.settlement_date.min()} to {np_early.settlement_date.max()}",
        "", "No archived forecasts exist before 2024-03, so this run is optimistic.", "",
        _table(metrics(np_early)), "",
        "Notes:",
        "- NESO's forecast is published at about 09:33 on D-1, after the 09:00 decision, so it uses more "
        "information than WattIf. It is the bar to match.",
        "- Pinball loss is averaged over the quantiles 0.05, 0.1, 0.25, 0.5, 0.75, 0.9 and 0.95.",
        "- Nominal coverage is 80% for P10–P90 and 90% for P05–P95.",
        f"- Calibrated: each quantile is shifted by how it missed over the previous {CAL_DAYS} days of "
        "out-of-sample predictions (made before the month starts). Phase 4 uses the calibrated quantiles.", "",
    ])


def main() -> None:
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    p = calibrate(run(t))
    p.to_parquet(OUT, index=False)
    REPORT.write_text(report(p))
    print(f"wrote {OUT} and {REPORT}")


if __name__ == "__main__":
    main()
