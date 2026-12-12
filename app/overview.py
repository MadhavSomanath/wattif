"""For a leader with 30 seconds: what was decided, by whom, and whether anything looks off."""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from wattif.live import UK
from wattif.ui import (BLUE, GRAY, NESO, STAND_INS, Day, Headline, card, clock, current_day, headline, hover, live_decisions,
                       money, nice, past_results)

RECENT = 30  # days


def error_trend(errors: pd.DataFrame) -> alt.Chart:
    """Average error over the 30 days before each date."""
    d = errors[["WattIf", NESO]].rolling(RECENT).mean().dropna().mul(100)
    d.index = pd.to_datetime(d.index)
    long = d.rename_axis("Day").reset_index().melt("Day", var_name="Method", value_name="Error")
    return alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=alt.X("Day:T", title=None, axis=alt.Axis(format="%b %Y", grid=False)),
        y=alt.Y("Error:Q", title="Average error (%)", scale=alt.Scale(zero=True)),
        color=alt.Color("Method:N", title=None, legend=alt.Legend(orient="top"), scale=alt.Scale(domain=["WattIf", NESO], range=[BLUE, GRAY])),
        tooltip=[alt.Tooltip("Day:T", title="30 days to", format="%d %b %Y"), "Method", alt.Tooltip("Error:Q", format=".1f")],
    ).properties(height=200, background="transparent")


def day_shape(day: Day, h: Headline) -> alt.Chart:
    """The amount to buy through the day, inside the likely range."""
    buy = day.log.bought_q.to_numpy() if day.decided else h.buy
    d = clock(day.date).assign(buy=buy, low=np.quantile(h.paths, 0.1, axis=0), high=np.quantile(h.paths, 0.9, axis=0))
    x = alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M", grid=False))
    band = alt.Chart(d).mark_area(opacity=0.25, color=BLUE).encode(
        x=x, y=alt.Y("low:Q", title="MWh per half-hour", scale=alt.Scale(zero=False)), y2="high:Q")
    line = alt.Chart(d).mark_line(color=BLUE, strokeWidth=2.5).encode(x=x, y="buy:Q")
    return (band + line + hover(d, [("buy", "Buy"), ("low", "Likely use, from"), ("high", "Likely use, to")])).properties(height=230, background="transparent")


day = current_day()
h, live_days = headline(day), live_decisions()
r, errors, costs, gap = past_results()
log, due = day.log, pd.Timestamp(day.date) - pd.Timedelta(days=1)

a, b = st.columns([3, 2], vertical_alignment="center")
a.title(nice(day.date))
with b.container(horizontal=True, horizontal_alignment="right"):
    if day.decided:
        when = pd.to_datetime(log.acted_at.dropna().iloc[0]).tz_convert(UK)
        st.badge(f"Decided by {log.approver.dropna().iloc[0]}, {when:%H:%M} UK", color="green", icon=":material/check:")
    elif day.example:
        st.badge("Example day", color="gray")
    else:
        st.badge(f"Awaiting decision, due {due:%a} 09:00 UK", color="orange", icon=":material/schedule:")

left, right = st.columns([2, 5])
with left.container(border=True, key="card-answer", height="stretch"):
    buy = log.bought_q.sum() if day.decided else h.buy.sum()
    st.metric("Buying" if day.decided else "WattIf recommends", f"{buy:,.0f} MWh")
    if day.decided and (log.action == "overridden").any():
        st.caption(f"{buy / h.buy.sum() - 1:+.1%} on WattIf: {log.override_reason.dropna().iloc[0]}")
    if not day.blended:
        st.caption("NESO's forecast not included")
    st.metric("Likely use", f"{h.low / 1000:.1f}k to {h.high / 1000:.1f}k", help="MWh. 8 in 10 of the 1,000 imagined days land in this range.")
    st.metric("Against last week", f"{buy / h.last_week.sum() - 1:+.1%}")
with right, card("The day ahead", "shape", info="Line: amount to buy. Shaded: likely use.", height="stretch"):
    st.altair_chart(day_shape(day, h), width="stretch")

recent, acted = errors.iloc[-RECENT:].mean(), live_days[live_days.by.notna()]
tiles = [("health", f"WattIf error, {RECENT} days", f"{recent.WattIf:.1%}", f"Usually {errors.WattIf.mean():.1%}"),
         ("neso", f"NESO error, {RECENT} days", f"{recent[NESO]:.1%}", "As shown by 09:00"),
         ("bad", "Cost of a bad day", money(costs.WattIf.quantile(0.95)), "1 day in 20 costs more"),
         ("people", "Changed by people", f"{int(acted.changed.sum())} of {len(acted)} days" if len(acted) else "None yet", "Live days only")]
for col, (name, label, value, note) in zip(st.columns(4), tiles):
    with col.container(border=True, key=f"card-{name}", height="stretch"):
        st.metric(label, value)
        st.caption(note)

with card("Forecast error over time", "trend", f"{RECENT}-day average, tested to {pd.Timestamp(errors.index[-1]):%d %b %Y}. Lower is better."):
    st.altair_chart(error_trend(errors), width="stretch")

if len(acted):
    with card("Decisions", "recent"):
        show = pd.DataFrame({
            "Day": pd.to_datetime(acted.target_date).map(lambda d: f"{d:%a} {d.day} {d:%b %Y}"), "WattIf (MWh)": acted.recommended,
            "Bought (MWh)": acted.bought, "By": acted.by, "Why changed": acted.reason, "Used (MWh)": acted.used, "Cost (£)": acted.cost})
        for c in [c for c in show if "(" in c]:
            show[c] = show[c].map("{:,.0f}".format, na_action="ignore")
        st.dataframe(show.astype(object).fillna("–"), hide_index=True, width="stretch")
st.caption(STAND_INS)
