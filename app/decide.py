"""For the analyst, before 09:00: how much to buy, which hours deserve a second look, and the decision itself."""
from contextlib import closing

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from wattif import ledger, live
from wattif.ui import AMBER, BLUE, GRAY, GREEN, INK, ORANGE, STAND_INS, Day, card, clock, current_day, headline, hover, imagine, nice, world

DRAWN = 100  # paths drawn out of the 1,000
WHAT_IFS = {"Cold snap": (-5, 0, -50), "Bright day": (0, 50, 0), "Mild, windy": (4, 0, 50), "Reset": (0, 0, 0)}


def paths_chart(buy: np.ndarray, paths: np.ndarray, last_week: np.ndarray, date: str, test: np.ndarray | None,
                parts: pd.DataFrame | None) -> alt.Chart:
    """Possible days as thin lines, with the real purchase on top. `test` is the purchase under changed weather;
    `parts` holds the two forecasts behind the number, shown in place of last week."""
    c = clock(date)
    thin = pd.DataFrame(paths[:DRAWN].T, index=c.start).rename_axis("start").melt(ignore_index=False, var_name="path", value_name="MWh").reset_index()
    names = {"buy": ("WattIf recommends", BLUE), "last_week": ("Used last week", INK)}
    if parts is not None:
        names = {"buy": names["buy"], "neso": ("NESO", GREEN), "alone": ("WattIf without NESO", AMBER)}
    d = c.assign(buy=buy, last_week=last_week, low=np.quantile(paths, 0.1, axis=0), high=np.quantile(paths, 0.9, axis=0))
    if parts is not None:
        d = d.assign(neso=parts.neso.to_numpy(), alone=parts.alone.to_numpy())
    if test is not None:
        names["test"] = ("Test only", ORANGE)
        d["test"] = test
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
    return (cloud + line + hover(d, tips)).properties(height=300, background="transparent")


def blocks(date: str, buy: np.ndarray, paths: np.ndarray, last_week: np.ndarray) -> pd.DataFrame:
    """The day in six 4-hour blocks. `unsure` is half the likely range as a share of the middle."""
    hour = clock(date).start.dt.hour.to_numpy() // 4 * 4
    rows = []
    for h in range(0, 24, 4):
        use, low, mid, high = hour == h, *np.quantile(paths[:, hour == h].sum(axis=1), [0.1, 0.5, 0.9])
        rows.append({"Hours": f"{h:02d}:00–{h + 4:02d}:00", "Buy (MWh)": buy[use].sum(), "Likely use (MWh)": f"{low:,.0f} to {high:,.0f}",
                     "Against last week": 100 * (buy[use].sum() / last_week[use].sum() - 1), "unsure": 100 * (high - low) / 2 / mid})
    return pd.DataFrame(rows)


def unsure_chart(table: pd.DataFrame) -> alt.Chart:
    """One column per 4-hour block, the least sure one picked out."""
    d = table.assign(Label=table.unsure.map("±{:.0f}%".format), worst=table.unsure == table.unsure.max())
    base = alt.Chart(d).encode(x=alt.X("Hours:N", title=None, sort=None, axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
                               y=alt.Y("unsure:Q", axis=None, scale=alt.Scale(domain=[0, d.unsure.max() * 1.25])))
    bar = base.mark_bar(size=44, cornerRadiusEnd=4).encode(
        color=alt.condition("datum.worst", alt.value(BLUE), alt.value(GRAY)),
        tooltip=["Hours", alt.Tooltip("Buy (MWh):Q", format=",.0f"), "Likely use (MWh)", alt.Tooltip("Label:N", title="Could be off by")])
    return (bar + base.mark_text(dy=-9, color=INK).encode(text="Label:N")).properties(height=150, background="transparent")


def what_if_panel() -> None:
    def use(values):
        st.session_state.temp, st.session_state.sun, st.session_state.wind = values
    cols = st.columns(2) * 2
    for col, (name, values) in zip(cols, WHAT_IFS.items()):
        col.button(name, on_click=use, args=(values,), width="stretch")
    with st.expander("Set your own"):
        st.slider("Temperature (°C)", -5, 5, 0, key="temp", format="%d")
        st.slider("Sunshine (%)", -50, 50, 0, step=10, key="sun", format="%d")
        st.slider("Wind (%)", -50, 50, 0, step=10, key="wind", format="%d")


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
    st.caption("Can't be undone. Nothing is bought.")


day = current_day()
h = headline(day)
real = imagine(*day.key, 0, 0, 0)[0]
change = tuple(st.session_state.get(k, 0) for k in ("temp", "sun", "wind"))
now, paths = imagine(*day.key, *change)
t = world(*day.key)[0]
temp = {d: t[t.settlement_date == d].temp_c_d2.mean() for d in (day.date, h.last_week_date)}

st.title(nice(day.date))
tiles = [("buy", "WattIf recommends", f"{h.buy.sum():,.0f} MWh", f"{1 - real.share[0]:.0%} NESO, {real.share[0]:.0%} WattIf" if day.blended else "WattIf's own forecast only"),
         ("range", "Likely use", f"{h.low / 1000:.1f}k to {h.high / 1000:.1f}k", "8 in 10 imagined days"),
         ("week", "Against last week", f"{h.against_last_week:+.1%}", f"{h.last_week.sum():,.0f} MWh used"),
         ("weather", "Weather forecast", f"{temp[day.date]:.0f} °C", f"{temp[h.last_week_date]:.0f} °C last week")]
for col, (name, label, value, note) in zip(st.columns(4), tiles):
    with col.container(border=True, key=f"card-{name}", height="stretch"):
        st.metric(label, value)
        st.caption(note)

left, right = st.columns([7, 3])
with left:
    with card("How the day could go", "paths", info=f"Each grey line is one possible day: {DRAWN} of the 1,000 WattIf imagined."):
        if any(change):
            more = now.buy.sum() / h.buy.sum() - 1
            st.badge(f"Test only: {now.buy.sum():,.0f} MWh ({more:+.1%}). The real amount is still {h.buy.sum():,.0f} MWh.", color="orange", icon=":material/science:")
        st.altair_chart(paths_chart(h.buy, paths, h.last_week, day.date, now.buy.to_numpy() if any(change) else None,
                                    real if day.blended and st.session_state.get("parts") and not any(change) else None), width="stretch")
    table = blocks(day.date, h.buy, h.paths, h.last_week)
    with card("Least sure hours", "blocks", info="How far off WattIf could be, either way, in 8 of 10 imagined days."):
        st.altair_chart(unsure_chart(table), width="stretch")
        with st.expander("See the numbers"):
            st.dataframe(table.rename(columns={"unsure": "Could be off by"}), hide_index=True, width="stretch", column_config={
                "Buy (MWh)": st.column_config.NumberColumn(format="%,.0f"),
                "Against last week": st.column_config.NumberColumn(format="%+.1f%%"),
                "Could be off by": st.column_config.NumberColumn(format="±%.1f%%")})
            final = day.log.bought_q.to_numpy() if day.decided else h.buy
            out = pd.DataFrame({"date": day.date, "period": now.period, "from": clock(day.date).start.dt.strftime("%H:%M"), "mwh": np.round(final, 1)})
            st.download_button("Download all half-hours (CSV)", out.to_csv(index=False), f"wattif-{day.date}.csv", "text/csv")
with right:
    with card("Your decision", "decision"):
        decision(day)
    if day.blended:
        with card("The two forecasts", "parts", info="Middle forecast for the whole day. The mix is reset each month to what worked best on earlier days."):
            a, b = st.columns(2)
            a.metric("NESO", f"{real.neso.sum() / 1000:.1f}k")
            b.metric("WattIf alone", f"{real.alone.sum() / 1000:.1f}k")
            st.toggle("Show both on the chart", key="parts", disabled=any(change))
    elif not day.example:
        with card("NESO not included", "parts", "Made from WattIf's own forecast only, which has been less accurate."):
            pass
    with card("Test the weather", "whatif", "Doesn't change the real amount.",
              "A rough guide. Only demand reacts: prices and this morning's demand stay as they are, and the range is untested for changed weather."):
        what_if_panel()
st.caption(STAND_INS)
