"""For anyone asking "can I trust this?": all past days together, then any one of them."""
import datetime as dt
import random

import altair as alt
import pandas as pd
import streamlit as st

from wattif.ui import (BLUE, GRAY, MWH, NESO, ORANGE, PROCESSED, STAND_INS, bars, card, clock, hover, money, nice,
                       past_results, percent)


def day_chart(d: pd.DataFrame, lines: dict[str, tuple[str, str]]) -> alt.Chart:
    """The likely range (p10 to p90) as a band, with one line per entry of `lines` (column: name, colour)."""
    x = alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M"))
    band = alt.Chart(d).mark_area(opacity=0.18, color=BLUE).encode(
        x=x, y=alt.Y("p10:Q", title="MWh per half-hour", scale=alt.Scale(zero=False)), y2="p90:Q")
    long = d.melt("start", list(lines), "col", "MWh")
    long["Line"] = long.col.map({k: v[0] for k, v in lines.items()})
    line = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=x, y="MWh:Q",
        color=alt.Color("Line:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=[v[0] for v in lines.values()], range=[v[1] for v in lines.values()])))
    tips = [(k, v[0]) for k, v in lines.items()] + [("p10", "Range, low"), ("p90", "Range, high")]
    return (band + line + hover(d, tips)).properties(height=340, background="transparent")


def track_record(errors: pd.DataFrame, costs: pd.DataFrame, gap: tuple[float, float]) -> None:
    """All past days together: error first, then pounds with how sure we are."""
    left, right = st.columns(2, gap="large")
    left.markdown("**How far off, on average**")
    left.altair_chart(bars(errors.mean(), percent, "Average error"), width="stretch")
    left.caption(f"NESO, the grid operator, is more accurate: WattIf was closer on {(errors.WattIf < errors[NESO]).mean():.0%} of days.")
    right.markdown("**What being wrong cost per year**")
    right.altair_chart(bars(costs.sum() * 365 / len(costs), money, "Cost per year"), width="stretch")
    if gap[0] < 0 < gap[1]:
        right.caption(f"WattIf against NESO is too close to call: anywhere from {money(-gap[0])} worse to {money(gap[1])} better. "
                      "Cost also depends on luck with prices, so trust the error more.")
    else:
        right.caption(f"WattIf against NESO: between {money(gap[0])} and {money(gap[1])} saved.")
    st.markdown("**So why use it?** Not instead of NESO's forecast, but with it: in tests, blending the two beat NESO alone. "
                "Today's recommendation does not use the blend yet.")


@st.cache_data
def ranges() -> pd.DataFrame:
    """WattIf's likely range for every past half-hour."""
    bt = pd.read_parquet(PROCESSED / "backtest.parquet", columns=["settlement_date", "settlement_period", "weather", "cq10", "cq90"])
    return bt[bt.weather == "forecast"].drop(columns=["weather"])


def past_day(r: pd.DataFrame, errors: pd.DataFrame, costs: pd.DataFrame) -> None:
    """One past day: what each method said, what people used, how far off each was."""
    dates = list(costs.index)
    # the newest day can lack weather for its last half-hour, so start one day earlier
    st.session_state.setdefault("day", dt.date.fromisoformat(dates[-2]))
    pick = lambda d: st.session_state.update(day=dt.date.fromisoformat(d))
    a, b, c, _ = st.columns([2, 1, 1, 2], vertical_alignment="bottom")
    a.date_input("Day", key="day", min_value=dt.date.fromisoformat(dates[0]), max_value=dt.date.fromisoformat(dates[-1]))
    b.button("Random day", on_click=lambda: pick(random.choice(dates)), width="stretch")
    c.button("Costliest day", on_click=lambda: pick(costs.WattIf.idxmax()), width="stretch")
    date = st.session_state.day.isoformat()
    if date not in costs.index:
        st.info("No complete data for that day. Pick another.")
        return
    ours, theirs = errors.loc[date, "WattIf"], errors.loc[date, NESO]
    st.markdown(f"**{nice(date)}: {'WattIf' if ours < theirs else 'NESO'} was closer.** WattIf was off by {ours:.1%}, NESO by {theirs:.1%}.")
    d = r[r.settlement_date == date].rename(columns={"settlement_period": "period"}).merge(clock(date), on="period")
    d = d.merge(ranges()[lambda x: x.settlement_date == date].rename(columns={"settlement_period": "period"}), on="period")
    d = d.assign(**{n: d[k] * MWH for n, k in [("actual", "y"), ("wattif", "cq50"), ("neso_q", "neso"), ("p10", "cq10"), ("p90", "cq90")]})
    left, right = st.columns([3, 2], gap="large")
    left.altair_chart(day_chart(d, {"actual": ("What people used", ORANGE), "wattif": ("WattIf", BLUE), "neso_q": ("NESO", GRAY)}), width="stretch")
    left.caption("Shaded: the range WattIf thought likely. Lines are the forecasts, before any buying rule.")
    right.markdown("**How far off**")
    right.altair_chart(bars(errors.loc[date], percent, "Average error"), width="stretch")
    right.markdown("**What being wrong cost**")
    right.altair_chart(bars(costs.loc[date], money, "Cost that day"), width="stretch")
    right.caption("Compared with knowing demand exactly. A minus means the miss happened to pay off.")


st.title("Track record")
r, errors, costs, gap = past_results()
with card("How well has WattIf done?", "record", f"Over {len(costs):,} past days. Shorter is better."):
    track_record(errors, costs, gap)
with card("Check any past day", "past"):
    past_day(r, errors, costs)
st.caption(STAND_INS)
