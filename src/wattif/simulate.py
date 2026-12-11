"""Phase 4: 1,000 possible tomorrows of demand and imbalance spread for one day.

Demand: each half-hour's calibrated quantiles (from the backtest) give its own range. A Gaussian
copula ties the 48 half-hours together, so a path that runs high in the morning tends to stay high,
as real forecast misses do. The correlation between half-hours is measured on out-of-sample misses
from before the main window, so it uses no data from the days it is applied to.

Spread (imbalance price minus MID, the stand-in day-ahead price): sampled from past half-hours with
a similar demand miss and a similar time of day (§6: start with empirical bins).
"""
import argparse
from statistics import NormalDist

import numpy as np
import pandas as pd

from .ingest.fetch import DATA

ALPHAS = np.array([0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95])
CQ = ["cq05", "cq10", "cq25", "cq50", "cq75", "cq90", "cq95"]
N = 1000
CORR_UNTIL = "2024-02-29"  # copula fitted on misses before the main window (2024-03 onward)
SPREAD_DAYS = 365  # trailing history for the spread bins
ERROR_BINS = 5  # quantile bins of the demand miss
BANDS = 4  # time-of-day bands: night, morning, afternoon, evening
_N01 = NormalDist()
_cdf = np.vectorize(_N01.cdf)
_inv = np.vectorize(_N01.inv_cdf)


def quantile_at(q: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Demand at probability u for each half-hour, from its 7 quantiles (q: periods x 7).

    Linear between quantiles; beyond P05/P95 the outer slope continues, so tails are not cut off.
    """
    out = np.empty_like(u)
    for p in range(q.shape[0]):
        x, y = ALPHAS, q[p]
        lo = y[0] + (u[:, p] - x[0]) * (y[1] - y[0]) / (x[1] - x[0])
        hi = y[-1] + (u[:, p] - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2])
        out[:, p] = np.where(u[:, p] < x[0], lo, np.where(u[:, p] > x[-1], hi, np.interp(u[:, p], x, y)))
    return np.maximum(out, 0.0)


def pit(q: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Where each outcome fell in its forecast range, as a probability (inverse of quantile_at)."""
    u = np.array([np.interp(v, row, ALPHAS) for v, row in zip(y, q)])
    # outside P05-P95: invert the extended outer slopes, kept inside (0.001, 0.999)
    lo = ALPHAS[0] + (y - q[:, 0]) * (ALPHAS[1] - ALPHAS[0]) / np.maximum(q[:, 1] - q[:, 0], 1e-9)
    hi = ALPHAS[-1] + (y - q[:, -1]) * (ALPHAS[-1] - ALPHAS[-2]) / np.maximum(q[:, -1] - q[:, -2], 1e-9)
    u = np.where(y < q[:, 0], lo, np.where(y > q[:, -1], hi, u))
    return np.clip(u, 0.001, 0.999)


def fit_correlation(bt: pd.DataFrame) -> np.ndarray:
    """50 x 50 correlation of misses between half-hours, from 48-period days before the main window."""
    h = bt[(bt.weather == "near_perfect") & (bt.settlement_date <= CORR_UNTIL)].dropna(subset=CQ + ["y"])
    h = h.assign(z=_inv(pit(h[CQ].to_numpy(), h.y.to_numpy())))
    wide = h.pivot(index="settlement_date", columns="settlement_period", values="z")
    wide = wide[wide.notna().sum(axis=1) == 48].iloc[:, :48]
    c48 = np.corrcoef(wide.to_numpy().T)
    # shortcut: 50-period days reuse periods 47-48 for the two extra half-hours; fine for 2 days a year.
    idx = np.r_[np.arange(48), 46, 47]
    return c48[np.ix_(idx, idx)]


def _sqrt(c: np.ndarray) -> np.ndarray:
    vals, vecs = np.linalg.eigh(c)
    return vecs * np.sqrt(np.clip(vals, 0, None))


def spread_history(bt: pd.DataFrame, t: pd.DataFrame) -> pd.DataFrame:
    """Past (demand miss, spread, period) triples from out-of-sample forecasts."""
    h = bt[bt.weather == "near_perfect"][["settlement_date", "settlement_period", "y", "cq50"]]
    prices = t[["settlement_date", "settlement_period", "system_price", "mid_price"]]
    h = h.merge(prices, on=["settlement_date", "settlement_period"]).dropna()
    h["date"] = pd.to_datetime(h.settlement_date)
    h["miss"] = h.y - h.cq50
    h["spread"] = h.system_price - h.mid_price
    return h[["date", "settlement_period", "miss", "spread"]]


def _band(period: np.ndarray, periods_in_day: int) -> np.ndarray:
    return np.minimum(((period - 1) * BANDS) // periods_in_day, BANDS - 1)


def simulate_day(day: pd.DataFrame, corr_sqrt: np.ndarray, hist: pd.DataFrame, rng: np.random.Generator,
                 n: int = N) -> tuple[np.ndarray, np.ndarray]:
    """n tomorrows for one day: demand (n x periods, MW) and spread (n x periods, £/MWh).

    `day` holds that day's rows from the backtest, sorted by period. `hist` must hold only days
    known at decision time (the caller filters it).
    """
    p = len(day)
    z = rng.standard_normal((n, corr_sqrt.shape[1])) @ corr_sqrt[:p].T
    q = day[CQ].to_numpy()
    demand = quantile_at(q, _cdf(z))

    miss = demand - day.cq50.to_numpy()
    edges = np.quantile(hist.miss, np.linspace(0, 1, ERROR_BINS + 1)[1:-1])
    sim_cell = np.digitize(miss, edges) * BANDS + _band(np.arange(1, p + 1), p)
    h_cell = np.digitize(hist.miss, edges) * BANDS + _band(hist.settlement_period.to_numpy(), 48)
    h_spread = hist.spread.to_numpy()
    spread = np.empty_like(demand)
    # shortcut: spreads are drawn independently per half-hour; fine for per-half-hour decisions,
    # understates whole-day price risk. Upgrade if a daily risk figure is reported.
    for cell in np.unique(sim_cell):
        pool = h_spread[h_cell == cell]
        mask = sim_cell == cell
        spread[mask] = rng.choice(pool, mask.sum())
    return demand, spread


class Simulator:
    """Holds the fitted pieces; `day(date)` returns that day's 1,000 tomorrows."""

    def __init__(self, bt: pd.DataFrame, t: pd.DataFrame, weather: str = "forecast", seed: int = 0):
        self.bt = bt[bt.weather == weather].sort_values(["settlement_date", "settlement_period"])
        self.corr_sqrt = _sqrt(fit_correlation(bt))
        self.hist = spread_history(bt, t)
        self.seed = seed

    def day(self, date: str, n: int = N):
        rows = self.bt[self.bt.settlement_date == date]
        d = pd.Timestamp(date)
        # spreads up to D-2 are settled by 09:00 on D-1
        hist = self.hist[(self.hist.date < d - pd.Timedelta(days=1))
                         & (self.hist.date >= d - pd.Timedelta(days=SPREAD_DAYS + 1))]
        rng = np.random.default_rng([self.seed, int(d.strftime("%Y%m%d"))])
        demand, spread = simulate_day(rows, self.corr_sqrt, hist, rng, n)
        return rows, demand, spread


def load() -> Simulator:
    bt = pd.read_parquet(DATA / "processed" / "backtest.parquet")
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    return Simulator(bt, t)


def main() -> None:
    from . import simcheck
    ap = argparse.ArgumentParser(description="Simulate 1,000 tomorrows: coverage check, or a fan chart for one day.")
    ap.add_argument("--date", help="draw the fan chart for this day (YYYY-MM-DD)")
    a = ap.parse_args()
    sim = load()
    if a.date:
        print("wrote", simcheck.fan_chart(sim, a.date))
    else:
        simcheck.main(sim)


if __name__ == "__main__":
    main()
