"""Phase 6: choose how much to buy for each half-hour, and score it in pounds.

Cost of one half-hour against perfect foresight = (S - P_DA) x (D - Q), where S is the imbalance
price and P_DA the day-ahead price (stand-in: APX MID). Single imbalance pricing makes this linear
in Q, so "lowest expected cost" always lands on an edge of the forecast range: it bets on the sign
of the spread. The main rule therefore picks the Q with the lowest 75th-percentile cost across the
1,000 tomorrows (decided with the user, 11 Dec 2026); lowest expected cost is shown for comparison.

Demand is national demand x market share, standing in for a supplier's portfolio. The choice of Q
does not depend on the share; pounds scale with it.
"""
import numpy as np
import pandas as pd

from .simulate import load

SHARE = 0.05
GRID = 41  # candidate purchases per half-hour, evenly spaced from P05 to P95
RULES = {
    "wattif_p75": "WattIf (lowest P75 cost)",
    "wattif_median": "WattIf middle forecast",
    "wattif_expected": "WattIf lowest expected cost",
    "neso": "NESO forecast (09:33, after decision)",
    "last_week": "Last week",
    "avg_4_weeks": "4-week average",
}
# Spread scenarios: (multiplier when the system is short, i.e. spread > 0; multiplier when spread < 0)
SCENARIOS = {
    "As happened": (1.0, 1.0),
    "Spreads 50% smaller": (0.5, 0.5),
    "Spreads 50% larger": (1.5, 1.5),
    "Short side 50% costlier": (1.5, 1.0),
    "Long side 50% costlier": (1.0, 1.5),
}


def scale(spread: np.ndarray, up: float, down: float) -> np.ndarray:
    return np.where(spread > 0, spread * up, spread * down)


def choose(day: pd.DataFrame, demand: np.ndarray, spread: np.ndarray) -> dict[str, np.ndarray]:
    """Purchase in MW (national scale) per half-hour for each WattIf rule."""
    grid = np.linspace(day.cq05.to_numpy(), day.cq95.to_numpy(), GRID)  # GRID x periods
    cost = spread[None] * (demand[None] - grid[:, None, :])  # GRID x sims x periods
    cols = np.arange(grid.shape[1])
    return {
        "wattif_p75": grid[np.quantile(cost, 0.75, axis=1).argmin(0), cols],
        "wattif_expected": grid[cost.mean(1).argmin(0), cols],
        "wattif_median": day.cq50.to_numpy(),
    }


def run() -> pd.DataFrame:
    """One row per half-hour and scenario: actuals and each rule's purchase (MW, national scale)."""
    sim = load()
    actual_spread = sim.hist.set_index(["date", "settlement_period"]).spread
    out = []
    for date in sim.bt.settlement_date.unique():
        day, demand, spread = sim.day(date)
        s_act = actual_spread.reindex(pd.MultiIndex.from_arrays(
            [pd.to_datetime(day.settlement_date), day.settlement_period])).to_numpy()
        for name, (up, down) in SCENARIOS.items():
            q = choose(day, demand, scale(spread, up, down))
            out.append(day[["settlement_date", "settlement_period", "y", "cq50", "neso", "last_week", "avg_4_weeks"]]
                       .assign(scenario=name, spread=scale(s_act, up, down), **q))
    return pd.concat(out, ignore_index=True)


def score(r: pd.DataFrame, share: float = SHARE) -> pd.DataFrame:
    """Cost against perfect foresight, £ per half-hour, for each rule (MW x 0.5 h = MWh)."""
    return pd.DataFrame({k: r.spread * (r.y - r[k]) * 0.5 * share for k in RULES}, index=r.index)
