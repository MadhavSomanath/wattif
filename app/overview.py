"""For a leader with 30 seconds: what was decided, by whom, and whether anything looks off."""
import altair as alt
import pandas as pd
import streamlit as st

from wattif.live import UK
from wattif.ui import BLUE, GRAY, NESO, STAND_INS, card, current_day, imagine, live_decisions, money, nice, past_results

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
    ).properties(height=240, background="transparent")


day = current_day()
log, live_days = day.log, live_decisions()
r, errors, costs, gap = past_results()
st.title("Overview")

with card(nice(day.date), "status"):
    buy = imagine(*day.key, 0, 0, 0)[0].buy.sum() if day.example else log.recommended_q.sum()
    left, right = st.columns([2, 3], gap="large", vertical_alignment="center")
    if day.decided:
        bought, who = log.bought_q.sum(), log.approver.dropna().iloc[0]
        changed = log[log.action == "overridden"]
        left.badge("Decided", color="green", icon=":material/check:")
        left.metric("Amount to buy", f"{bought:,.0f} MWh")
        when = pd.to_datetime(log.acted_at.dropna().iloc[0]).tz_convert(UK)
        how = (f"Changed by {bought / buy - 1:+.1%} from WattIf's {buy:,.0f} MWh. Reason: {changed.override_reason.iloc[0]}."
               if len(changed) else "Accepted as WattIf recommended.")
        right.markdown(f"**Approved by {who}** at {when:%H:%M} UK on {when.day} {when:%B}.\n\n{how}")
    else:
        left.badge("Example day" if day.example else "Waiting for a decision", color="gray" if day.example else "orange", icon=":material/schedule:")
        left.metric("WattIf recommends", f"{buy:,.0f} MWh")
        right.markdown("This is a past day, shown as an example." if day.example else "Nobody has accepted or changed this yet. The analyst does that on the **Decide** page.")

a, b, c = st.columns(3)
recent, usual = errors.WattIf.iloc[-RECENT:].mean(), errors.WattIf.mean()
with a.container(border=True, key="card-health", height="stretch"):
    st.metric(f"Forecast error, last {RECENT} tested days", f"{recent:.1%}", f"{100 * (recent - usual):+.1f} points on its usual {usual:.1%}", delta_color="inverse")
with b.container(border=True, key="card-bad", height="stretch"):
    st.metric("Cost of a bad day", money(costs.WattIf.quantile(0.95)), help="What being wrong cost on the worst 1 day in 20.")
    st.caption(f"1 day in 20 costs more. The worst cost {money(costs.WattIf.max())}, on {nice(costs.WattIf.idxmax())}.")
with c.container(border=True, key="card-people", height="stretch"):
    acted = live_days[live_days.by.notna()]
    st.metric("Days a person changed the amount", f"{int(acted.changed.sum())} of {len(acted)}" if len(acted) else "None decided yet")
    st.caption("Counts live decisions only, not the test period.")

with card("Recent decisions", "recent", "Real days only. Results fill in once demand and prices are published."):
    show = pd.DataFrame({
        "Day": pd.to_datetime(live_days.target_date).dt.date, "WattIf said (MWh)": live_days.recommended,
        "Decided (MWh)": live_days.bought, "By": live_days.by.fillna("Waiting"), "Why changed": live_days.reason,
        "People used (MWh)": live_days.used, "Cost of being wrong (£)": live_days.cost})
    for c in [c for c in show if "(" in c]:
        show[c] = show[c].map("{:,.0f}".format, na_action="ignore")
    show["Day"] = show.Day.map(lambda d: f"{d:%a} {d.day} {d:%b %Y}")
    st.dataframe(show.astype(object).fillna("–"), hide_index=True, width="stretch")

with card("Is the forecast getting better or worse?", "trend", f"Average error over the {RECENT} days before each date, test period to {nice(errors.index[-1])}. Lower is better."):
    st.altair_chart(error_trend(errors), width="stretch")
st.caption(STAND_INS)
