"""Does WattIf plus NESO's forecast beat NESO alone? The plan and pass mark are in docs/neso-test.md.

An experiment for a decision made after 09:33. The live model does not use any of this.
"""
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import features
from .evidence import KEY, cost, yearly
from .ingest.fetch import DATA
from .models import quantile_lgbm

START = "2024-06"
DOC, OUT = Path("docs/neso-test.md"), DATA / "processed" / "neso_test.parquet"
RESULT = "\n## Result\n"
CANDIDATES = {"blend": "Blend", "correction": "Correction"}
NO_WEATHER = [c for c in features.FEATURES if c not in
           [*features.WEATHER, "temp_day_mean", "solar_mw_est", "solar_change_mw"]]  # no same-day weather
INPUTS = [*NO_WEATHER, "neso_level", "neso_miss_2d", "neso_miss_7d", "neso_miss_week", "neso_miss_morning"]


def inputs(t: pd.DataFrame) -> pd.DataFrame:
    """WattIf's non-weather inputs plus NESO's forecast and its misses known by 09:33 on D-1."""
    f = features.build(t, forecast_weather=True)
    f["miss"] = f.y / f.neso_forecast  # what the correction model learns
    f["neso_level"] = f.neso_forecast / f.level
    by_key = f.set_index(["date", "settlement_period"]).miss
    for days in (2, 7):
        f[f"neso_miss_{days}d"] = by_key.reindex(pd.MultiIndex.from_arrays(
            [f.date - pd.Timedelta(days=days), f.settlement_period])).to_numpy()
    daily = f.groupby("date").miss.mean()
    f["neso_miss_week"] = f.date.map(daily.rolling(7, min_periods=4).mean().shift(2, freq="D"))  # 7 days to D-2
    morning = f[f.settlement_period <= features.MORNING_PERIODS].groupby("date").miss.mean()
    f["neso_miss_morning"] = f.date.map(morning.shift(1, freq="D"))
    return f


def blend_weight(y: np.ndarray, wattif: np.ndarray, neso: np.ndarray) -> float:
    """WattIf's share (0 to 1) with the lowest average error."""
    shares = np.linspace(0, 1, 41)
    return float(shares[np.argmin([np.mean(np.abs(y - (w * wattif + (1 - w) * neso)) / y) for w in shares])])


def run(f: pd.DataFrame, wattif: pd.DataFrame) -> pd.DataFrame:
    """Both candidates, month by month. Each month learns only from days before the last day of the month before."""
    f = f.merge(wattif, on=KEY, how="left", validate="1:1")
    f = f[f.y.notna() & f.neso_forecast.notna()]
    out = []
    for m in pd.period_range(START, f.date.max(), freq="M"):
        known = f[f.date < m.start_time - pd.Timedelta(days=1)]
        month = f[(f.date.dt.to_period("M") == m) & f.cq50.notna()]
        both = known[known.cq50.notna()]
        w = blend_weight(both.y.to_numpy(), both.cq50.to_numpy(), both.neso_forecast.to_numpy())
        model = lgb.train({**quantile_lgbm.PARAMS, "objective": "quantile", "alpha": 0.5},
                          lgb.Dataset(known[INPUTS], known.miss, categorical_feature=["day_of_week"]), quantile_lgbm.ROUNDS)
        out.append(month[[*KEY, "y", "cq50"]].assign(
            neso=month.neso_forecast, blend=w * month.cq50 + (1 - w) * month.neso_forecast,
            correction=model.predict(month[INPUTS]) * month.neso_forecast, share=w))
        print(f"{m}: WattIf share {w:.0%}, {len(known):,} rows", flush=True)
    return pd.concat(out, ignore_index=True)


def gain(r: pd.DataFrame, column: str) -> pd.Series:
    """Points of average error saved against NESO, per half-hour."""
    return 100 * ((r.y - r.neso).abs() - (r.y - r[column]).abs()) / r.y


def gain_range(g: pd.Series, dates: pd.Series, draws: int = 10000) -> tuple[float, float]:
    """97.5% range of the average gain, from resampling whole weeks."""
    weeks = g.groupby(pd.to_datetime(dates).dt.to_period("W")).agg(["sum", "count"]).to_numpy()
    pick = np.random.default_rng(0).integers(0, len(weeks), (draws, len(weeks)))
    total = weeks[pick].sum(axis=1)
    return tuple(np.quantile(total[:, 0] / total[:, 1], [0.0125, 0.9875]))


def passes(r: pd.DataFrame, column: str) -> bool:
    """The pass mark in docs/neso-test.md."""
    g = gain(r, column)
    return bool(g.mean() >= 0.1 and gain_range(g, r.settlement_date)[0] > 0
                and (g.groupby(r.settlement_date.str[:4]).mean() > 0).all())


def report(r: pd.DataFrame, spread: pd.Series) -> str:
    err = lambda x, c: f"{100 * ((x.y - x[c]).abs() / x.y).mean():.2f}%"
    years = sorted(r.settlement_date.str[:4].unique())
    r = r.assign(spread=spread.to_numpy())
    priced = r[r.spread.notna()]
    lines = [f"{r.settlement_date.min()} to {r.settlement_date.max()}, {r.settlement_date.nunique():,} days. Made by `uv run python -m wattif.neso_test`.", "",
             "| Method | Average error | Average miss (MW) | " + " | ".join(years) + " | Cost per year |", "|---" * (len(years) + 4) + "|"]
    for c, name in {"neso": "NESO alone", "cq50": "WattIf alone", **CANDIDATES}.items():
        by_year = " | ".join(err(r[r.settlement_date.str[:4] == y], c) for y in years)
        lines.append(f"| {name} | {err(r, c)} | {(r.y - r[c]).abs().mean():,.0f} | {by_year} | £{yearly(cost(priced, priced[c]), priced.settlement_date) / 1e6:.2f}m |")
    lines += ["", "| Candidate | Error saved against NESO (points) | 97.5% range | Closer than NESO | Passes |", "|---|---|---|---|---|"]
    for c, name in CANDIDATES.items():
        g = gain(r, c)
        lo, hi = gain_range(g, r.settlement_date)
        lines.append(f"| {name} | {g.mean():+.2f} | {lo:+.2f} to {hi:+.2f} | {(g.groupby(r.settlement_date).mean() > 0).mean():.0%} of days | {'Yes' if passes(r, c) else 'No'} |")
    lines += ["", f"WattIf's share in the blend ran from {r.share.min():.0%} to {r.share.max():.0%}. "
              "Costs use a 5% market share and the Market Index price in place of the day-ahead price, and mix forecast quality with luck on prices."]
    return "\n".join(lines) + "\n"


def main() -> None:
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    bt = pd.read_parquet(DATA / "processed" / "backtest.parquet")
    r = run(inputs(t), bt[bt.weather == "forecast"][[*KEY, "cq50"]])
    r.to_parquet(OUT, index=False)
    score = pd.read_parquet(DATA / "processed" / "scorecard.parquet", columns=[*KEY, "spread"])
    spread = r[KEY].merge(score, on=KEY, how="left", validate="1:1").spread
    DOC.write_text(DOC.read_text().split(RESULT)[0] + RESULT + "\n" + report(r, spread))
    print(f"wrote {OUT} and {DOC}")


if __name__ == "__main__":
    main()
