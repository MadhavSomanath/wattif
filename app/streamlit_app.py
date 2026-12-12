"""Phase 8 dashboard, first version. Run from the repo root: uv run streamlit run app/streamlit_app.py"""
import datetime as dt
import random
from contextlib import closing

import altair as alt
import pandas as pd
import streamlit as st

from wattif import ledger
from wattif.decide import SHARE, score
from wattif.ingest.calendar import settlement_calendar
from wattif.ingest.fetch import DATA
from wattif.live import UK

BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"
METHODS = {"wattif_p75": "WattIf", "neso": "NESO's forecast", "last_week": "Same as last week", "avg_4_weeks": "4-week average"}
MWH = 0.5 * SHARE  # national MW to the supplier's MWh per half-hour
STAND_INS = (f"The supplier is imaginary: {SHARE:.0%} of national demand. The Market Index price stands in for the "
             "day-ahead auction price.")


def clock(date: str) -> pd.DataFrame:
    """Local start time of each half-hour."""
    c = settlement_calendar(date, date)
    start = c.start_utc.dt.tz_convert(UK).dt.tz_localize(None)
    return pd.DataFrame({"period": c.settlement_period, "start": start})


def nice(date) -> str:
    d = pd.Timestamp(date)
    return f"{d:%A} {d.day} {d:%B %Y}"


def pounds(v: float) -> str:
    return f"{'−' if v < 0 else ''}£{abs(v):,.0f}"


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
    near = alt.selection_point(nearest=True, on="pointerover", fields=["start"], empty=False)
    tips = [alt.Tooltip("start:T", title="Half-hour from", format="%H:%M")] + [
        alt.Tooltip(f"{k}:Q", title=v[0], format=",.0f") for k, v in lines.items()] + [
        alt.Tooltip("p10:Q", title="Range low", format=",.0f"), alt.Tooltip("p90:Q", title="Range high", format=",.0f")]
    rule = alt.Chart(d).mark_rule(color=GRAY).encode(
        x=x, opacity=alt.condition(near, alt.value(0.6), alt.value(0)), tooltip=tips).add_params(near)
    return (band + line + rule).properties(height=320)


def tomorrow() -> None:
    with closing(ledger.connect(ledger.DB)) as con:
        log = pd.read_sql("SELECT * FROM log WHERE mode = 'live' AND target_date = "
                          "(SELECT max(target_date) FROM decisions WHERE mode = 'live') ORDER BY period", con)
    if log.empty:
        st.info("No live recommendation yet. Run `uv run wattif-tomorrow` between 08:00 and 09:00 UK time.")
        return
    date, today = log.target_date[0], dt.datetime.now(UK).date().isoformat()
    if date <= today:
        st.warning(f"This is the latest recommendation, for {nice(date)}. There is none for tomorrow yet: "
                   "run `uv run wattif-tomorrow` between 08:00 and 09:00 UK time.")
    total, mid = log.recommended_q.sum(), log.forecast_p50.sum()
    st.subheader(f"Buy {total:,.0f} MWh for {nice(date)}")
    gap = total - mid
    st.write(f"WattIf's middle forecast is {mid:,.0f} MWh. It suggests buying {abs(gap):,.0f} MWh "
             f"{'more' if gap > 0 else 'less'}, because recent price gaps make that the cheaper side to be wrong on.")
    d = log.merge(clock(date), on="period").rename(columns={"forecast_p10": "p10", "forecast_p90": "p90"})
    st.altair_chart(day_chart(d, {"recommended_q": ("WattIf: buy this", BLUE), "forecast_p50": ("Middle forecast", GRAY)}),
                    width="stretch")
    st.caption("Shaded: demand should land in here about 8 days in 10. " + STAND_INS)

    if log.action.notna().any():
        changed = log[log.action == "overridden"]
        st.success(f"Decided by {log.approver.dropna().iloc[0]}: buy {log.bought_q.sum():,.0f} MWh. "
                   + (f"{len(changed)} half-hours changed: {changed.override_reason.iloc[0]}." if len(changed) else "Accepted as recommended."))
        return
    if date <= today:
        return
    st.markdown("#### Your decision")
    choice = st.radio("Decision", ["Accept the whole day", "Accept, but change one block"], label_visibility="collapsed")
    periods, change, reason = [], 0, None
    if choice != "Accept the whole day":
        times = d.start.dt.strftime("%H:%M").tolist()
        a, b, c = st.columns(3)
        first = a.selectbox("From", times, index=times.index("16:00"))
        ends = times[times.index(first) + 1:] + ["24:00"]
        last = b.selectbox("To", ends, index=min(5, len(ends) - 1))
        change = c.number_input("Change (%)", -50, 50, 5)
        begin = times.index(first)
        periods = d.period[begin:begin + 1 + ends.index(last)]
        reason = st.text_input("Why?", placeholder="For example: colder than forecast")
        extra = (log.recommended_q[log.period.isin(periods)] * change / 100).sum()
        st.write(f"New total: **{total + extra:,.0f} MWh** ({extra:+,.0f}).")
    who = st.text_input("Your name")
    st.caption("This is saved to the decision log and cannot be changed afterwards. Nothing is bought.")
    if st.button("Save decision", type="primary"):
        if not who.strip() or (len(periods) and not reason.strip()):
            st.error("Add your name" + (" and a reason for the change." if len(periods) else "."))
            return
        with closing(ledger.connect(ledger.DB)) as con:
            ledger.record_day(con, log, who.strip(), periods, change / 100, reason)
        st.rerun()


@st.cache_data
def history() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Each past half-hour with every method's purchase, and each method's cost per day in £."""
    key = ["settlement_date", "settlement_period"]
    r = pd.read_parquet(DATA / "processed" / "decisions.parquet")
    r = r[r.scenario == "As happened"]
    bt = pd.read_parquet(DATA / "processed" / "backtest.parquet", columns=[*key, "weather", "cq10", "cq90"])
    r = r.merge(bt[bt.weather == "forecast"].drop(columns="weather"), on=key)
    return r, score(r)[list(METHODS)].groupby(r.settlement_date).sum().rename(columns=METHODS)


def cost_bars(costs: pd.Series, per: str) -> alt.Chart:
    """One bar per method, cheapest first, with the cost written beside it."""
    c = costs.sort_values().rename_axis("Method").reset_index(name="Cost")
    c["Label"] = c.Cost.map(pounds)
    y = alt.Y("Method:N", title=None, sort=c.Method.tolist(), axis=alt.Axis(labelLimit=200, ticks=False, domain=False))
    pad = max(c.Cost.abs().max() * 0.25, 1)
    x = alt.X("Cost:Q", axis=None, scale=alt.Scale(
        domain=[min(0, c.Cost.min()) - (pad if c.Cost.min() < 0 else 0), max(0, c.Cost.max()) + pad]))
    ink = "#fafafa" if st.context.theme.type == "dark" else "#191919"
    bars = alt.Chart(c).mark_bar(height=18, cornerRadiusEnd=4).encode(
        x=x, y=y, color=alt.condition("datum.Method == 'WattIf'", alt.value(BLUE), alt.value(GRAY)),
        tooltip=["Method", alt.Tooltip("Label:N", title=f"Cost {per}")])
    text = lambda test, **k: alt.Chart(c).transform_filter(test).mark_text(color=ink, **k).encode(x=x, y=y, text="Label:N")
    return (bars + text("datum.Cost >= 0", align="left", dx=5) + text("datum.Cost < 0", align="right", dx=-5)).properties(height=140)


def past_day() -> None:
    if not all((DATA / "processed" / f).exists() for f in ("decisions.parquet", "backtest.parquet")):
        st.info("No past results yet. Run `uv run wattif-backtest` and then `uv run wattif-decide`.")
        return
    r, costs = history()
    st.subheader("How would each method have done?")
    st.write("Pick a real past day. Every method says how much to buy; then we see what people used and what the miss cost.")
    dates = list(costs.index)
    # the newest day can lack weather for its last half-hour, so start one day earlier
    st.session_state.setdefault("day", dt.date.fromisoformat(dates[-2]))
    pick = lambda d: st.session_state.update(day=dt.date.fromisoformat(d))
    a, b, c = st.columns([2, 1, 1], vertical_alignment="bottom")
    a.date_input("Day", key="day", min_value=dt.date.fromisoformat(dates[0]), max_value=dt.date.fromisoformat(dates[-1]))
    b.button("Random day", on_click=lambda: pick(random.choice(dates)), width="stretch")
    c.button("WattIf's worst day", on_click=lambda: pick(costs.WattIf.idxmax()), width="stretch")
    date = st.session_state.day.isoformat()
    if date not in costs.index:
        st.info("No complete data for that day. Pick another.")
        return
    day = costs.loc[date]
    wattif, neso = day["WattIf"], day["NESO's forecast"]
    st.markdown(f"#### {nice(date)}: WattIf {'beat' if wattif < neso else 'lost to'} NESO by {pounds(abs(wattif - neso))}")
    d = r[r.settlement_date == date].rename(columns={"settlement_period": "period"}).merge(clock(date), on="period")
    d = d.assign(**{n: d[k] * MWH for n, k in [("actual", "y"), ("wattif", "wattif_p75"), ("neso_q", "neso"), ("p10", "cq10"), ("p90", "cq90")]})
    st.altair_chart(day_chart(d, {"actual": ("What people used", ORANGE), "wattif": ("WattIf's purchase", BLUE),
                                  "neso_q": ("NESO's forecast", GRAY)}), width="stretch")
    st.markdown("**What the miss cost that day**")
    st.altair_chart(cost_bars(day, "that day"), width="stretch")
    st.caption("Cost of the miss: the extra paid compared with knowing demand exactly. Below zero means the miss happened to pay off.")

    st.markdown(f"#### Over all {len(costs):,} days")
    year = costs.sum() * 365 / len(costs)
    ahead = year["NESO's forecast"] - year["WattIf"]
    st.write(f"Per year, WattIf costs {pounds(abs(ahead))} {'less' if ahead > 0 else 'more'} than buying NESO's forecast, "
             f"and {pounds(year['4-week average'] - year['WattIf'])} less than buying the 4-week average.")
    st.altair_chart(cost_bars(year, "per year"), width="stretch")
    wins = {m: (costs.WattIf < costs[m]).mean() for m in costs if m != "WattIf"}
    st.write(f"Day by day it is close to a coin toss: WattIf was cheaper than NESO on {wins[METHODS['neso']]:.0%} of days, than last week's "
             f"demand on {wins[METHODS['last_week']]:.0%} and than the 4-week average on {wins[METHODS['avg_4_weeks']]:.0%}. "
             "The yearly gaps come from how big the bad days are.")
    st.caption("NESO is the grid operator. Its forecast comes out about half an hour after the 09:00 decision, so it has newer "
               "information than WattIf. " + STAND_INS)


st.set_page_config(page_title="WattIf", page_icon="⚡", layout="centered")
st.title("WattIf")
st.write("How much electricity should a supplier buy today for tomorrow? Buy too little or too much, and the gap is settled at a price nobody knows yet.")
one, two = st.tabs(["Tomorrow", "Test it against NESO"])
with one:
    tomorrow()
with two:
    past_day()
