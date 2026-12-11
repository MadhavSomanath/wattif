"""Phase 6: choose how much to buy for each half-hour, and score it in pounds.

Cost of one half-hour against perfect foresight = (S - P_DA) x (D - Q), where S is the imbalance
price and P_DA the day-ahead price (stand-in: APX MID). Single imbalance pricing makes this linear
in Q, so "lowest expected cost" always lands on an edge of the forecast range: it bets on the sign
of the spread. The main rule therefore picks the Q with the lowest 75th-percentile cost across the
1,000 tomorrows (decided with the user, 11 Dec 2026); lowest expected cost is shown for comparison.

Demand is national demand x market share, standing in for a supplier's portfolio. The choice of Q
does not depend on the share; pounds scale with it.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .ingest.fetch import DATA
from .see import AQUA, BLUE, MUTED, ORANGE, TEXT, YELLOW, _save  # importing see applies the chart style
from .simulate import load

SHARE = 0.05
GRID = 41  # candidate purchases per half-hour, evenly spaced from P05 to P95
DOC = Path("docs/decision.md")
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


def summary(r: pd.DataFrame) -> pd.DataFrame:
    c = score(r)
    daily = c.groupby(r.settlement_date).sum()
    days = len(daily)
    s = pd.DataFrame({
        "Total cost (£m)": c.sum() / 1e6,
        "Per year (£m)": c.sum() / 1e6 * 365 / days,
        "Per year per 1% share (£k)": c.sum() / 1e3 * 365 / days / (SHARE * 100),
        "Daily P75 (£k)": daily.quantile(0.75) / 1e3,
        "Daily P95 (£k)": daily.quantile(0.95) / 1e3,
        "Mean purchase vs middle forecast (MW)": pd.Series({k: (r[k] - r.cq50).mean() for k in RULES}),
    })
    s.index = [RULES[k] for k in s.index]
    return s


def _table(df: pd.DataFrame, fmt: str = "{:,.2f}") -> str:
    head = "| | " + " | ".join(df.columns) + " |"
    rows = ["| " + str(i) + " | " + " | ".join(fmt.format(v) for v in row) + " |" for i, row in zip(df.index, df.to_numpy())]
    return "\n".join([head, "|" + "---|" * (len(df.columns) + 1), *rows])


def chart(r: pd.DataFrame) -> Path:
    c = score(r).groupby(pd.to_datetime(r.settlement_date)).sum().cumsum() / 1e6
    fig, ax = plt.subplots(figsize=(8, 4.5))
    lines = []
    for k, color in [("wattif_p75", BLUE), ("wattif_median", AQUA), ("wattif_expected", YELLOW),
                     ("neso", MUTED), ("avg_4_weeks", ORANGE)]:
        (ln,) = ax.plot(c.index, c[k], color=color, lw=2 if k == "wattif_p75" else 1.3,
                        ls="--" if k == "neso" else "-", label=RULES[k])
        lines.append(ln)
    ax.set(title=f"Cumulative cost against perfect foresight, {SHARE:.0%} share",
           ylabel="£m (MID stands in for the day-ahead price)")
    ax.set_xlim(c.index[0], c.index[-1] + pd.Timedelta(days=200))
    for ln in lines:
        ax.annotate(ln.get_label(), (c.index[-1], ln.get_ydata()[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", color=TEXT, fontsize=8)
    _save(fig, "7-cumulative-cost")
    return Path("docs/figures/7-cumulative-cost.png")


def report(r: pd.DataFrame) -> str:
    base = r[r.scenario == "As happened"]
    s = summary(base)
    lo, hi = base.settlement_date.min(), base.settlement_date.max()
    p75 = s.loc[RULES["wattif_p75"]]
    sens = []
    for name in SCENARIOS:
        rs = r[r.scenario == name]
        tot = score(rs).sum() / 1e6 * 365 / rs.settlement_date.nunique()
        sens.append({"Scenario": name,
                     "WattIf P75 (£m/yr)": tot["wattif_p75"],
                     "Saving vs middle forecast (£m/yr)": tot["wattif_median"] - tot["wattif_p75"],
                     "Saving vs 4-week average (£m/yr)": tot["avg_4_weeks"] - tot["wattif_p75"],
                     "Saving vs last week (£m/yr)": tot["last_week"] - tot["wattif_p75"],
                     "Gap to NESO (£m/yr)": tot["wattif_p75"] - tot["neso"],
                     "Purchase vs middle (MW)": (rs.wattif_p75 - rs.cq50).mean()})
    sens = pd.DataFrame(sens).set_index("Scenario")
    daily = score(base).groupby(base.settlement_date).sum()
    worst = daily.wattif_p75.idxmax()
    worst_share = daily.wattif_p75.max() / daily.wattif_p75.sum()
    rest = daily.drop(worst)
    without = (rest.sum() / 1e6 * 365 / len(rest)).rename(RULES)
    guard = p75["Daily P95 (£k)"] <= s.loc[RULES["neso"], "Daily P95 (£k)"]
    fig = chart(base)
    return "\n".join([
        "# Phase 6: how much to buy, and what it is worth", "",
        f"Generated by `uv run wattif-decide`. {lo} to {hi}, {base.settlement_date.nunique()} days, forecast weather as it would run live.",
        f"Supplier = {SHARE:.0%} of national demand (stand-in for a real portfolio). Day-ahead price = APX MID (stand-in for the auction price).",
        "Cost is measured against perfect foresight: (imbalance price − MID) × (demand − purchase). Buying the exact outcome costs £0.", "",
        "## Main result", "",
        _table(s), "",
        f"- WattIf's P75 rule costs £{p75['Per year (£m)']:.2f}m a year at {SHARE:.0%} share (£{p75['Per year per 1% share (£k)']:.0f}k per 1% share).",
        f"- Against buying the middle forecast it saves £{s.loc[RULES['wattif_median'], 'Per year (£m)'] - p75['Per year (£m)']:.2f}m a year; against the 4-week average £{s.loc[RULES['avg_4_weeks'], 'Per year (£m)'] - p75['Per year (£m)']:.2f}m; against last week £{s.loc[RULES['last_week'], 'Per year (£m)'] - p75['Per year (£m)']:.2f}m.",
        f"- NESO's forecast, published after the 09:00 decision, costs £{s.loc[RULES['neso'], 'Per year (£m)']:.2f}m. It remains the bar.",
        f"- Guardrail (brief): WattIf's worst-5% day must be no worse than NESO's. {'Met' if guard else 'Not met'}: "
        f"£{p75['Daily P95 (£k)']:.1f}k against £{s.loc[RULES['neso'], 'Daily P95 (£k)']:.1f}k.",
        "- Lowest expected cost always buys at an edge of the forecast range (cost is linear in the purchase under single pricing), so it bets on the price direction. It costs the most of the WattIf rules.", "",
        f"![cumulative cost]({fig.relative_to('docs')})", "",
        "## One day dominates", "",
        f"The costliest day for WattIf was {worst}: {worst_share:.0%} of its total cost in one day. "
        "Without it, per year:", "",
        _table(without.to_frame("Per year (£m)")), "",
        "## Sensitivity", "",
        "Spreads in both the 1,000 tomorrows and the real outcomes are scaled, and WattIf re-decides. "
        "Scaling all spreads by the same factor leaves every decision unchanged and scales pounds with it; "
        "making one side costlier moves the purchase towards the safer side.", "",
        _table(sens), "",
        "Market share does not change any decision; pounds scale with it (see the per-1% column above).", "",
        "Notes:",
        "- Rows: half-hours where every rule has a purchase and both the imbalance price and MID are settled, so all rules are scored on the same half-hours.",
        "- Spreads in the 1,000 tomorrows come from the 365 days before each decision (to D-2); nothing from the scored day is used.",
    ]) + "\n"


def main() -> None:
    # same half-hours for every rule (baselines are missing after data gaps; MID has a few gaps)
    r = run().dropna(subset=["spread", *RULES])
    r.to_parquet(DATA / "processed" / "decisions.parquet")
    DOC.write_text(report(r))
    print(DOC.read_text()[:2500])


if __name__ == "__main__":
    main()
