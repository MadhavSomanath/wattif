"""Phase 2: six charts of the half-hourly table, plus the numbers quoted in docs/findings.md."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .ingest.fetch import DATA

FIG = Path("docs/figures")
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({
    "figure.figsize": (8, 4.5), "figure.dpi": 150, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlecolor": TEXT, "axes.titlelocation": "left", "lines.linewidth": 2, "font.size": 9,
})
RECENT = ("2023-01-01", "2025-12-31")  # three full recent years, after the 2022 shock
GW = 1000


def _save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png")
    plt.close(fig)


def _label_ends(ax, lines, gap: float = 0.9) -> None:
    """Name each line at its right end, pushing labels apart so they never overlap."""
    ends = sorted(((ln.get_ydata()[-1], ln) for ln in lines), key=lambda e: e[0])
    placed = []
    for y, ln in ends:
        ly = max(y, placed[-1] + gap) if placed else y
        placed.append(ly)
        ax.annotate(ln.get_label(), (ln.get_xdata()[-1], y), xytext=(ln.get_xdata()[-1] + 0.4, ly),
                    va="center", color=TEXT)


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    t = t[t.periods_in_day == 48]  # clock-change days would shift the daily shape
    d = pd.to_datetime(t.settlement_date)
    recent = t[t.settlement_date.between(*RECENT)]
    rd = pd.to_datetime(recent.settlement_date)
    hours = np.arange(48) / 2
    stats = {}

    # 1. Daily shape by season
    season = rd.dt.month.map({12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
                              6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn", 10: "Autumn", 11: "Autumn"})
    shape = recent.groupby([season, "settlement_period"]).nd.mean().unstack(0) / GW
    fig, ax = plt.subplots()
    lines = [ax.plot(hours, shape[s], color=c, label=s)[0]
             for s, c in zip(["Winter", "Autumn", "Spring", "Summer"], [BLUE, ORANGE, AQUA, YELLOW])]
    _label_ends(ax, lines)
    ax.set(title="Daily demand shape by season, 2023–2025", xlabel="Hour of day (UK time)",
           ylabel="National demand (GW)", xlim=(0, 26))
    ax.set_xticks(range(0, 25, 3))
    _save(fig, "1-daily-shape-by-season")
    stats["season_peak_gw"] = shape.max().round(1).to_dict()
    stats["season_trough_gw"] = shape.min().round(1).to_dict()
    stats["summer_midday_vs_morning_gw"] = round(shape["Summer"].iloc[24] - shape["Summer"].iloc[18], 1)

    # 2. Weekday vs weekend
    kind = np.where(recent.is_bank_holiday_ew, "Bank holiday",
                    np.select([recent.day_of_week == 5, recent.day_of_week == 6], ["Saturday", "Sunday"], "Weekday"))
    wk = recent.groupby([kind, "settlement_period"]).nd.mean().unstack(0) / GW
    fig, ax = plt.subplots()
    lines = [ax.plot(hours, wk[k], color=c, label=k)[0]
             for k, c in zip(["Weekday", "Saturday", "Sunday"], [BLUE, ORANGE, AQUA])]
    _label_ends(ax, lines)
    ax.set(title="Weekday vs weekend demand, 2023–2025", xlabel="Hour of day (UK time)",
           ylabel="National demand (GW)", xlim=(0, 26))
    ax.set_xticks(range(0, 25, 3))
    _save(fig, "2-weekday-vs-weekend")
    daily = recent.groupby([kind]).nd.mean() / GW
    stats["mean_gw_by_day_type"] = daily.round(2).to_dict()

    # 3. Demand vs temperature (daily means)
    day = recent.groupby("settlement_date").agg(nd=("nd", "mean"), temp=("temp_c", "mean"),
                                                 wkday=("day_of_week", "first"))
    day = day[day.wkday < 5]
    fig, ax = plt.subplots()
    ax.scatter(day.temp, day.nd / GW, s=8, color=BLUE, alpha=0.5, linewidths=0)
    ax.set(title="Daily demand vs temperature, weekdays 2023–2025", xlabel="GB population-weighted temperature (°C)",
           ylabel="Mean national demand (GW)")
    _save(fig, "3-demand-vs-temperature")
    cold, mild = day[day.temp < 15], day[day.temp >= 15]
    stats["gw_per_degC_below_15"] = round(np.polyfit(cold.temp, cold.nd / GW, 1)[0], 3)
    stats["gw_per_degC_above_15"] = round(np.polyfit(mild.temp, mild.nd / GW, 1)[0], 3)

    # 4. Midday demand vs solar (summer weekdays, 12:00-13:00)
    mid = recent[recent.settlement_period.isin([25, 26]) & rd.dt.month.isin([5, 6, 7, 8]) & (recent.day_of_week < 5)]
    fig, ax = plt.subplots()
    ax.scatter(mid.solar_wm2, mid.nd / GW, s=6, color=ORANGE, alpha=0.4, linewidths=0)
    ax.set(title="Midday demand vs sunshine, summer weekdays 2023–2025",
           xlabel="Solar radiation, population-weighted (W/m²)", ylabel="National demand 12:00–13:00 (GW)")
    _save(fig, "4-midday-demand-vs-solar")
    stats["gw_per_100wm2_midday"] = round(np.polyfit(mid.solar_wm2, mid.nd / GW, 1)[0] * 100, 2)
    stats["corr_midday_solar"] = round(mid[["solar_wm2", "nd"]].corr().iloc[0, 1], 2)

    # 5. Yearly trend: ND, and ND plus embedded wind and solar
    full = t[d.dt.year <= 2025]
    yr = full.groupby(pd.to_datetime(full.settlement_date).dt.year).agg(
        nd=("nd", "mean"), emb=("embedded_solar_mw", "mean"), wind=("embedded_wind_mw", "mean"))
    yr["underlying"] = yr.nd + yr.emb + yr.wind
    fig, ax = plt.subplots()
    lines = [ax.plot(yr.index, yr.underlying / GW, color=BLUE, label="Incl. embedded solar and wind")[0],
             ax.plot(yr.index, yr.nd / GW, color=ORANGE, label="National demand (ND)")[0]]
    ax.legend(frameon=False, loc="lower left", labelcolor=TEXT)
    ax.set(title="Yearly average demand, 2009–2025", xlabel="Year", ylabel="Average demand (GW)", ylim=(0, None))
    _save(fig, "5-yearly-trend")
    stats["nd_gw"] = {y: round(v / GW, 1) for y, v in yr.nd.items() if y in (2009, 2019, 2025)}
    stats["underlying_gw"] = {y: round(v / GW, 1) for y, v in yr.underlying.items() if y in (2009, 2019, 2025)}

    # 6. Spread (system price - MID) vs NESO forecast error
    s = t[t.demand_outturn.notna() & t.mid_price.notna() & t.system_price.notna()].copy()
    s["err_gw"] = (s.demand_outturn - s.neso_forecast) / GW
    s["spread"] = s.system_price - s.mid_price
    s["bin"] = (s.err_gw / 0.5).round() * 0.5
    b = s[s.bin.between(-3, 3)].groupby("bin").spread.agg(["median", lambda x: x.quantile(.25),
                                                          lambda x: x.quantile(.75), "count"])
    b.columns = ["median", "q25", "q75", "n"]
    fig, ax = plt.subplots()
    ax.fill_between(b.index, b.q25, b.q75, color=BLUE, alpha=0.18, linewidth=0, label="Middle 50% of half-hours")
    ax.plot(b.index, b["median"], color=BLUE, marker="o", markersize=5, label="Median")
    ax.axhline(0, color=MUTED, linewidth=0.8)
    ax.axvline(0, color=MUTED, linewidth=0.8)
    ax.legend(frameon=False, loc="upper left", labelcolor=TEXT)
    ax.set(title="Imbalance spread by NESO forecast error, Apr 2021 – Dec 2026",
           xlabel="Demand outturn minus NESO day-ahead forecast (GW, 0.5 GW bins)",
           ylabel="System price − MID (£/MWh)")
    _save(fig, "6-spread-vs-forecast-error")
    stats["spread_median_by_err_gw"] = b["median"].round(1).to_dict()
    stats["corr_err_spread"] = round(s[["err_gw", "spread"]].corr().iloc[0, 1], 2)
    stats["corr_err_spread_2023_on"] = round(s[s.settlement_date >= "2023"][["err_gw", "spread"]].corr().iloc[0, 1], 2)
    stats["share_short_when_err_gt_1gw"] = round((s[s.err_gw > 1].niv_mwh > 0).mean(), 2)
    stats["share_short_when_err_lt_-1gw"] = round((s[s.err_gw < -1].niv_mwh > 0).mean(), 2)

    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
