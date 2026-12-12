"""For the analyst, before 09:00: how much to buy, which hours deserve a second look, and the decision itself."""
from contextlib import closing

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from wattif import ledger, live
from wattif.ui import BLUE, GRAY, INK, MWH, ORANGE, STAND_INS, Day, card, clock, current_day, hover, imagine, nice, world

DRAWN = 100  # paths drawn out of the 1,000
WHAT_IFS = {"Cold snap": (-5, 0, -50), "Bright day": (0, 50, 0), "Mild, windy": (4, 0, 50), "Reset": (0, 0, 0)}


def paths_chart(now: pd.DataFrame, paths: np.ndarray, base: pd.DataFrame, last_week: np.ndarray, date: str, changed: bool) -> alt.Chart:
    """Possible days as thin lines, with the purchase and last week's real use on top."""
    c = clock(date)
    thin = pd.DataFrame(paths[:DRAWN].T, index=c.start).rename_axis("start").melt(ignore_index=False, var_name="path", value_name="MWh").reset_index()
    names = {"buy": ("What to buy", BLUE), "last_week": ("Used last week", INK)}
    d = c.merge(now, on="period").assign(low=np.quantile(paths, 0.1, axis=0), high=np.quantile(paths, 0.9, axis=0))
    d["last_week"] = last_week
    if changed:
        names["before"] = ("What to buy with the real forecast", ORANGE)
        d["before"] = base.buy
    x = alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M", grid=False))
    cloud = alt.Chart(thin).mark_line(strokeWidth=0.7, opacity=0.25, color=GRAY).encode(
        x=x, y=alt.Y("MWh:Q", title="MWh per half-hour", scale=alt.Scale(zero=False)), detail="path:N")
    long = d.melt("start", list(names), "col", "MWh")
    long["Line"] = long.col.map({k: v[0] for k, v in names.items()})
    line = alt.Chart(long).mark_line().encode(
        x=x, y="MWh:Q", strokeWidth=alt.condition("datum.col == 'last_week'", alt.value(1.2), alt.value(2.5)), color=alt.Color(
        "Line:N", title=None, legend=alt.Legend(orient="top", labelLimit=260),
        scale=alt.Scale(domain=[v[0] for v in names.values()], range=[v[1] for v in names.values()])))
    tips = [(k, v[0]) for k, v in names.items()] + [("low", "Likely range, from"), ("high", "Likely range, to")]
    return (cloud + line + hover(d, tips)).properties(height=360, background="transparent")


def blocks(date: str, buy: np.ndarray, paths: np.ndarray, last_week: np.ndarray) -> pd.DataFrame:
    """The day in six 4-hour blocks. `unsure` is half the likely range as a share of the middle."""
    hour = clock(date).start.dt.hour.to_numpy() // 4 * 4
    rows = []
    for h in range(0, 24, 4):
        use, low, mid, high = hour == h, *np.quantile(paths[:, hour == h].sum(axis=1), [0.1, 0.5, 0.9])
        rows.append({"Hours": f"{h:02d}:00–{h + 4:02d}:00", "Buy (MWh)": buy[use].sum(), "Likely use (MWh)": f"{low:,.0f} to {high:,.0f}",
                     "Against last week": 100 * (buy[use].sum() / last_week[use].sum() - 1), "unsure": 100 * (high - low) / 2 / mid})
    return pd.DataFrame(rows)


def what_if_panel() -> None:
    st.slider("Temperature (°C)", -5, 5, 0, key="temp", format="%d")
    st.slider("Sunshine (%)", -50, 50, 0, step=10, key="sun", format="%d")
    st.slider("Wind (%)", -50, 50, 0, step=10, key="wind", format="%d")

    def use(values):
        st.session_state.temp, st.session_state.sun, st.session_state.wind = values
    cols = st.columns(2) * 2
    for col, (name, values) in zip(cols, WHAT_IFS.items()):
        col.button(name, on_click=use, args=(values,), width="stretch")


def decision(day: Day) -> None:
    """Accept or change the real recommendation. What-if changes never reach this card."""
    log, date = day.log, day.date
    if day.example:
        st.caption("An example day can't be decided.")
        return
    if day.decided:
        changed = log[log.action == "overridden"]
        st.success(f"Decided by {log.approver.dropna().iloc[0]}: buy {log.bought_q.sum():,.0f} MWh. "
                   + (f"{len(changed)} half-hours changed: {changed.override_reason.iloc[0]}." if len(changed) else "Accepted as recommended."))
        return
    if date <= live.uk_today().isoformat():
        st.caption("That day has started, so it can no longer be decided.")
        return
    total, times = log.recommended_q.sum(), clock(date).start.dt.strftime("%H:%M").tolist()
    choice = st.radio("Decision", ["Accept the whole day", "Accept, but change one block"], label_visibility="collapsed")
    periods, change, reason = [], 0, None
    if choice != "Accept the whole day":
        (a, b), c = st.columns(2), st
        first = times.index(a.selectbox("From", times, index=times.index("16:00")))
        ends = times[first + 1:] + ["24:00"]
        last = ends.index(b.selectbox("To", ends, index=min(5, len(ends) - 1)))
        change = c.number_input("Change (%)", -50, 50, 5)
        periods = log.period[first:first + 1 + last]
        extra = (log.recommended_q[log.period.isin(periods)] * change / 100).sum()
        reason = st.text_input("Why?", placeholder="Colder than forecast")
        st.write(f"New total: **{total + extra:,.0f} MWh** ({extra:+,.0f})")
    who = st.text_input("Your name")
    if st.button("Save decision", type="primary"):
        if not who.strip() or (len(periods) and not reason.strip()):
            st.error("Add your name" + (" and a reason for the change." if len(periods) else "."))
            return
        with closing(ledger.connect(ledger.DB)) as con:
            ledger.record_day(con, log, who.strip(), periods, change / 100, reason)
        st.rerun()
    st.caption("Saved to the decision log for good. Nothing is bought.")


day = current_day()
t = world(*day.key)[0]
base, base_paths = imagine(*day.key, 0, 0, 0)
change = tuple(st.session_state.get(k, 0) for k in ("temp", "sun", "wind"))
now, paths = imagine(*day.key, *change)
buy = base.buy.to_numpy() if day.example else day.log.recommended_q.to_numpy()
before = str((pd.Timestamp(day.date) - pd.Timedelta(days=7)).date())
# a clock-change day has 46 or 50 half-hours, so line last week up by period
last_week = base.period.map(t[t.settlement_date == before].set_index("settlement_period").demand_outturn * MWH).ffill().to_numpy()
low, high = np.quantile(base_paths.sum(axis=1), [0.1, 0.9])
temp = {d: t[t.settlement_date == d].temp_c_d2.mean() for d in (day.date, before)}

st.title(nice(day.date))
a, b, c, d = st.columns(4)
with a.container(border=True, key="card-buy", height="stretch"):
    st.metric("WattIf says buy", f"{buy.sum():,.0f} MWh")
with b.container(border=True, key="card-range", height="stretch"):
    st.metric("People will probably use", f"{low / 1000:.1f}k to {high / 1000:.1f}k", help="MWh. 8 in 10 of the 1,000 imagined days land in this range.")
with c.container(border=True, key="card-week", height="stretch"):
    st.metric("Against the same day last week", f"{buy.sum() / last_week.sum() - 1:+.1%}", help=f"People used {last_week.sum():,.0f} MWh on {nice(before)}.")
with d.container(border=True, key="card-weather", height="stretch"):
    st.metric("Weather forecast", f"{temp[day.date]:.0f} °C", f"{temp[day.date] - temp[before]:+.0f} °C on last week", delta_color="off", delta_arrow="off")

left, right = st.columns([7, 3])
with left, card("How the day could go", "paths", f"Each grey line is one possible day. {DRAWN} of the 1,000 are drawn."):
    if any(change):
        more = now.buy.sum() - base.buy.sum()
        st.markdown(f"With this weather, WattIf would buy **{now.buy.sum():,.0f} MWh**: "
                    f"**{abs(more):,.0f} MWh {'more' if more > 0 else 'less'}** ({more / base.buy.sum():+.1%}).")
    st.altair_chart(paths_chart(now, paths, base, last_week, day.date, any(change)), width="stretch")
table = blocks(day.date, buy, base_paths, last_week)
look = table.loc[table.unsure.idxmax()]
with left, card("Which hours need a second look?", "blocks", f"WattIf is least sure about {look.Hours}: it could be off by about {look.unsure:.0f}% either way."):
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Buy (MWh)": st.column_config.NumberColumn(format="%,.0f"),
        "Against last week": st.column_config.NumberColumn(format="%+.1f%%"),
        "unsure": st.column_config.ProgressColumn("How unsure", format="±%.1f%%", min_value=0, max_value=max(10.0, float(table.unsure.max())))})
    final = buy if day.example or not day.decided else day.log.bought_q.to_numpy()
    out = pd.DataFrame({"date": day.date, "period": base.period, "from": clock(day.date).start.dt.strftime("%H:%M"), "mwh": np.round(final, 1)})
    st.download_button("Download all half-hours (CSV)", out.to_csv(index=False), f"wattif-{day.date}.csv", "text/csv")
with right:
    with card("Your decision", "decision"):
        decision(day)
    with card("What if the weather changes?", "whatif"):
        what_if_panel()
        st.caption("A rough guide. Only demand reacts: prices and this morning's demand stay as they are, and the range is untested "
                   "for changed weather. The real recommendation stays the same.")

st.caption(STAND_INS)
