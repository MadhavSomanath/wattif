"""Phase 8 dashboard: the control room. Run from the repo root: uv run streamlit run app/streamlit_app.py"""
import datetime as dt
import random
from contextlib import closing

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from wattif import features, ledger, live
from wattif.decide import SHARE, score
from wattif.ingest.calendar import settlement_calendar
from wattif.ingest.fetch import DATA
from wattif.live import UK

BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"
METHODS = {"wattif_p75": "WattIf", "neso": "NESO's forecast", "last_week": "Same as last week", "avg_4_weeks": "4-week average"}
MWH = 0.5 * SHARE  # national MW to the supplier's MWh per half-hour
DRAWN = 100  # paths drawn out of the 1,000
PROCESSED = DATA / "processed"
WHAT_IFS = {"Cold snap": (-5, 0, -50), "Bright day": (0, 50, 0), "Mild, windy": (4, 0, 50), "Reset": (0, 0, 0)}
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


# ---------- the day on screen ----------

def live_log() -> pd.DataFrame:
    """The latest live recommendation, with any decision made on it."""
    with closing(ledger.connect(ledger.DB)) as con:
        return pd.read_sql("SELECT * FROM log WHERE mode = 'live' AND target_date = "
                           "(SELECT max(target_date) FROM decisions WHERE mode = 'live') ORDER BY period", con)


@st.cache_resource(show_spinner="Getting the model ready. The first time each month takes about a minute.")
def world(date: str, version: str, source: str, modified: float):
    """Everything needed to imagine `date`. `modified` refreshes it when the table behind it changes."""
    t, bt = pd.read_parquet(source), pd.read_parquet(PROCESSED / "backtest.parquet")
    return t, bt, live.saved_models(t, date, version), live.simulator(t, bt, date)


@st.cache_data(max_entries=200, show_spinner=False)
def imagine(date: str, version: str, source: str, modified: float, temp: int, sun: int, wind: int) -> tuple[pd.DataFrame, np.ndarray]:
    """The forecast, purchase and 1,000 paths for `date` under changed weather, in the supplier's MWh."""
    t, bt, models, sim = world(date, version, source, modified)
    day, paths = live.decide_day(sim, live.forecast(live.what_if(t, date, temp, sun / 100, wind / 100), bt, date, models))
    return pd.DataFrame({"period": day.settlement_period, "middle": day.cq50 * MWH, "buy": day.wattif_p75 * MWH}), paths * MWH


# ---------- the cards ----------

def step(n: int, title: str) -> None:
    st.markdown(f":blue[**{n}**]&ensp;**{title}**")


def known(t: pd.DataFrame, date: str) -> None:
    """Step 1: the facts the forecast starts from."""
    ago = lambda n: t[t.settlement_date == str((pd.Timestamp(date) - pd.Timedelta(days=n)).date())]
    morning = lambda d: d[d.settlement_period <= features.MORNING_PERIODS].demand_outturn.mean()
    temp, change = t[t.settlement_date == date].temp_c_d2.mean(), morning(ago(1)) / morning(ago(8)) - 1
    step(1, "What we know")
    st.metric("Forecast temperature", f"{temp:.0f} °C", border=False)
    st.caption(f"Demand the morning before was {abs(change):.0%} {'higher' if change > 0 else 'lower'} than a week earlier.")


def paths_chart(now: pd.DataFrame, paths: np.ndarray, base: pd.DataFrame, date: str, changed: bool) -> alt.Chart:
    """Possible days as thin lines, the middle forecast and the purchase on top."""
    c = clock(date)
    thin = pd.DataFrame(paths[:DRAWN].T, index=c.start).rename_axis("start").melt(ignore_index=False, var_name="path", value_name="MWh").reset_index()
    names = {"middle": ("Middle forecast", GRAY), "buy": ("What to buy", BLUE)}
    d = c.merge(now, on="period").assign(low=np.quantile(paths, 0.1, axis=0), high=np.quantile(paths, 0.9, axis=0))
    if changed:
        names["before"] = ("What to buy, weather unchanged", ORANGE)
        d["before"] = base.buy
    x = alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M", grid=False))
    cloud = alt.Chart(thin).mark_line(strokeWidth=0.7, opacity=0.22, color=BLUE).encode(
        x=x, y=alt.Y("MWh:Q", title="MWh per half-hour", scale=alt.Scale(zero=False)), detail="path:N")
    long = d.melt("start", list(names), "col", "MWh")
    long["Line"] = long.col.map({k: v[0] for k, v in names.items()})
    line = alt.Chart(long).mark_line(strokeWidth=2.5).encode(x=x, y="MWh:Q", color=alt.Color(
        "Line:N", title=None, legend=alt.Legend(orient="top", labelLimit=260),
        scale=alt.Scale(domain=[v[0] for v in names.values()], range=[v[1] for v in names.values()])))
    tips = [(k, v[0]) for k, v in names.items()] + [("low", "Likely range, low"), ("high", "Likely range, high")]
    return (cloud + line + hover(d, tips)).properties(height=360)


def hover(d: pd.DataFrame, tips: list[tuple[str, str]]) -> alt.Chart:
    """A vertical line that follows the pointer and lists the values at that half-hour."""
    near = alt.selection_point(nearest=True, on="pointerover", fields=["start"], empty=False)
    return alt.Chart(d).mark_rule(color=GRAY).encode(
        x="start:T", opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
        tooltip=[alt.Tooltip("start:T", title="Half-hour from", format="%H:%M")]
        + [alt.Tooltip(f"{k}:Q", title=n, format=",.0f") for k, n in tips]).add_params(near)


def what_if_panel() -> None:
    st.markdown("**What if the weather were different?**")
    st.slider("Temperature (°C)", -5, 5, 0, key="temp", format="%d")
    st.slider("Sunshine (%)", -50, 50, 0, step=10, key="sun", format="%d")
    st.slider("Wind (%)", -50, 50, 0, step=10, key="wind", format="%d")

    def use(values):
        st.session_state.temp, st.session_state.sun, st.session_state.wind = values
    cols = st.columns(2) * 2
    for col, (name, values) in zip(cols, WHAT_IFS.items()):
        col.button(name, on_click=use, args=(values,), width="stretch")


def decision(log: pd.DataFrame, date: str) -> None:
    """Accept or change the real recommendation. What-if changes never reach this card."""
    if log.action.notna().any():
        changed = log[log.action == "overridden"]
        st.success(f"Decided by {log.approver.dropna().iloc[0]}: buy {log.bought_q.sum():,.0f} MWh. "
                   + (f"{len(changed)} half-hours changed: {changed.override_reason.iloc[0]}." if len(changed) else "Accepted as recommended."))
        return
    if date <= live.uk_today().isoformat():
        st.caption("That day has started, so it can no longer be decided.")
        return
    total, times = log.recommended_q.sum(), clock(date).start.dt.strftime("%H:%M").tolist()
    choice = st.radio("Decision", ["Accept the whole day", "Accept, but change one block"], horizontal=True, label_visibility="collapsed")
    periods, change, reason = [], 0, None
    if choice != "Accept the whole day":
        a, b, c = st.columns(3)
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
    return (band + line + hover(d, tips)).properties(height=380)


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
    step(4, "Was it right? Test it against NESO on a real past day")
    dates = list(costs.index)
    # the newest day can lack weather for its last half-hour, so start one day earlier
    st.session_state.setdefault("day", dt.date.fromisoformat(dates[-2]))
    pick = lambda d: st.session_state.update(day=dt.date.fromisoformat(d))
    a, b, c, _ = st.columns([2, 1, 1, 3], vertical_alignment="bottom")
    a.date_input("Day", key="day", min_value=dt.date.fromisoformat(dates[0]), max_value=dt.date.fromisoformat(dates[-1]))
    b.button("Random day", on_click=lambda: pick(random.choice(dates)), width="stretch")
    c.button("WattIf's worst day", on_click=lambda: pick(costs.WattIf.idxmax()), width="stretch")
    date = st.session_state.day.isoformat()
    if date not in costs.index:
        st.info("No complete data for that day. Pick another.")
        return
    day = costs.loc[date]
    wattif, neso = day["WattIf"], day["NESO's forecast"]
    st.markdown(f"##### {nice(date)}: WattIf {'beat' if wattif < neso else 'lost to'} NESO by {pounds(abs(wattif - neso))}")
    d = r[r.settlement_date == date].rename(columns={"settlement_period": "period"}).merge(clock(date), on="period")
    d = d.assign(**{n: d[k] * MWH for n, k in [("actual", "y"), ("wattif", "wattif_p75"), ("neso_q", "neso"), ("p10", "cq10"), ("p90", "cq90")]})
    left, right = st.columns([3, 2], gap="large")
    left.altair_chart(day_chart(d, {"actual": ("What people used", ORANGE), "wattif": ("WattIf's purchase", BLUE),
                                    "neso_q": ("NESO's forecast", GRAY)}), width="stretch")
    with right:
        st.markdown("**What the miss cost that day**")
        st.altair_chart(cost_bars(day, "that day"), width="stretch")
        st.markdown(f"**Per year, over all {len(costs):,} days**")
        st.altair_chart(cost_bars(costs.sum() * 365 / len(costs), "per year"), width="stretch")
    st.caption("Cost of the miss: the extra paid compared with knowing demand exactly. Below zero means the miss happened to pay off.")
    wins = {m: (costs.WattIf < costs[m]).mean() for m in costs if m != "WattIf"}
    st.write(f"Day by day it is close to a coin toss: WattIf was cheaper than NESO on {wins[METHODS['neso']]:.0%} of days, than last week's "
             f"demand on {wins[METHODS['last_week']]:.0%} and than the 4-week average on {wins[METHODS['avg_4_weeks']]:.0%}. "
             "The yearly gaps come from how big the bad days are.")
    st.caption("NESO is the grid operator. Its forecast comes out about half an hour after the 09:00 decision, so it has newer "
               "information than WattIf. " + STAND_INS)


# ---------- the page ----------

def control_room() -> None:
    log, today = live_log(), live.uk_today().isoformat()
    built = [PROCESSED / f for f in ("halfhourly.parquet", "backtest.parquet")]
    if not all(f.exists() for f in built):
        st.info("No data yet. Run `uv run wattif-pull`, `wattif-build` and `wattif-backtest`.")
        return
    if len(log) and live.TABLE.exists():
        date, source = log.target_date[0], live.TABLE
    else:  # no live recommendation yet: show a real past day, clearly labelled
        # the newest day can lack weather for its last half-hour, so take the one before
        date = sorted(pd.read_parquet(built[1], columns=["settlement_date"]).settlement_date.unique())[-2]
        log, source = log.iloc[:0], built[0]
    try:
        key = (date, ledger.model_version(), str(source), source.stat().st_mtime)
    except SystemExit as e:  # model code has uncommitted changes, so no version to name
        st.error(str(e))
        return
    if log.empty:
        st.info(f"Example day: {nice(date)}. For tomorrow, run `uv run wattif-tomorrow` between 08:00 and 09:00 UK time.")
    elif date <= today:
        st.warning(f"Latest recommendation: {nice(date)}. For tomorrow, run `uv run wattif-tomorrow` between 08:00 and 09:00 UK time.")

    base, base_paths = imagine(*key, 0, 0, 0)
    change = tuple(st.session_state.get(k, 0) for k in ("temp", "sun", "wind"))
    now, paths = imagine(*key, *change)
    totals = base_paths.sum(axis=1)
    buy = log.recommended_q.sum() if len(log) else base.buy.sum()
    gap = buy - base.middle.sum()

    cards = st.columns(4)
    with cards[0].container(border=True, height="stretch"):
        known(world(*key)[0], date)
    with cards[1].container(border=True, height="stretch"):
        step(2, "1,000 possible days")
        st.metric("Likely total use (MWh)", f"{np.quantile(totals, 0.1) / 1000:.1f}k–{np.quantile(totals, 0.9) / 1000:.1f}k")
        st.caption("8 in 10 of the imagined days land in this range.")
    with cards[2].container(border=True, height="stretch"):
        step(3, "What to buy")
        st.metric(f"For {pd.Timestamp(date):%A} {pd.Timestamp(date).day} {pd.Timestamp(date):%B}", f"{buy:,.0f} MWh")
        st.caption(f"{abs(gap):,.0f} MWh {'above' if gap > 0 else 'below'} the middle forecast: recent prices make that the cheaper side to be wrong on.")
    with cards[3].container(border=True, height="stretch"):
        step(4, "Was it right?")
        if (PROCESSED / "decisions.parquet").exists():
            costs = history()[1]
            year = costs.sum() * 365 / len(costs)
            st.metric("Cost of misses per year", f"£{year['WattIf'] / 1e6:.2f}m")
            st.caption(f"NESO's forecast: £{year[METHODS['neso']] / 1e6:.2f}m. 4-week average: £{year[METHODS['avg_4_weeks']] / 1e6:.2f}m.")

    left, right = st.columns([3, 1])
    with left.container(border=True, height="stretch"):
        step(2, f"1,000 ways {nice(date)} could go")
        if any(change):
            more = now.buy.sum() - base.buy.sum()
            st.markdown(f"With this weather, WattIf would buy **{now.buy.sum():,.0f} MWh**: "
                        f"**{abs(more):,.0f} MWh {'more' if more > 0 else 'less'}** ({more / base.buy.sum():+.1%}).")
        else:
            st.markdown("Each thin line is one possible day. Move the sliders to change the weather and see the day, and the purchase, move.")
        st.altair_chart(paths_chart(now, paths, base, date, any(change)), width="stretch")
        st.caption(f"{DRAWN} of the 1,000 days are drawn.")
    with right.container(border=True, height="stretch"):
        what_if_panel()
        st.caption("Only demand reacts to the weather here. Prices stay as they have been over the last year. Moving a slider never changes the real recommendation.")

    if len(log):
        with st.container(border=True):
            step(3, f"Your decision: buy {buy:,.0f} MWh for {nice(date)}?")
            decision(log, date)
    with st.container(border=True):
        past_day()


st.set_page_config(page_title="WattIf", page_icon="⚡", layout="wide")
st.title("WattIf")
st.markdown("How much electricity should a supplier buy today for tomorrow? WattIf imagines 1,000 possible tomorrows, "
            "then picks the purchase that keeps the cost down when the guess is wrong.")
control_room()
