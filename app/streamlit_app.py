"""Phase 8 dashboard: the control room. Run from the repo root: uv run streamlit run app/streamlit_app.py"""
import datetime as dt
import random
from contextlib import closing

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from wattif import evidence, ledger, live
from wattif.decide import SHARE
from wattif.ingest.calendar import settlement_calendar
from wattif.ingest.fetch import DATA
from wattif.live import UK

BLUE, ORANGE, GRAY, INK, CARD = "#4c9aff", "#e07b3c", "#9aa4b0", "#e8ecf1", "#1a2028"  # the theme is in .streamlit/config.toml
NESO = "NESO's forecast"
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


# ---------- the parts of the page ----------

def paths_chart(now: pd.DataFrame, paths: np.ndarray, base: pd.DataFrame, date: str, changed: bool) -> alt.Chart:
    """Possible days as thin lines, with the purchase on top."""
    c = clock(date)
    thin = pd.DataFrame(paths[:DRAWN].T, index=c.start).rename_axis("start").melt(ignore_index=False, var_name="path", value_name="MWh").reset_index()
    names = {"buy": ("What to buy", BLUE)}
    d = c.merge(now, on="period").assign(low=np.quantile(paths, 0.1, axis=0), high=np.quantile(paths, 0.9, axis=0))
    if changed:
        names["before"] = ("What to buy with the real forecast", ORANGE)
        d["before"] = base.buy
    x = alt.X("start:T", title=None, axis=alt.Axis(format="%H:%M", grid=False))
    cloud = alt.Chart(thin).mark_line(strokeWidth=0.7, opacity=0.25, color=GRAY).encode(
        x=x, y=alt.Y("MWh:Q", title="MWh per half-hour", scale=alt.Scale(zero=False)), detail="path:N")
    long = d.melt("start", list(names), "col", "MWh")
    long["Line"] = long.col.map({k: v[0] for k, v in names.items()})
    line = alt.Chart(long).mark_line(strokeWidth=2.5).encode(x=x, y="MWh:Q", color=alt.Color(
        "Line:N", title=None, legend=alt.Legend(orient="top", labelLimit=260),
        scale=alt.Scale(domain=[v[0] for v in names.values()], range=[v[1] for v in names.values()])))
    tips = [(k, v[0]) for k, v in names.items()] + [("low", "Likely range, from"), ("high", "Likely range, to")]
    return (cloud + line + hover(d, tips)).properties(height=360, background="transparent")


def hover(d: pd.DataFrame, tips: list[tuple[str, str]]) -> alt.Chart:
    """A vertical line that follows the pointer and lists the values at that half-hour."""
    near = alt.selection_point(nearest=True, on="pointerover", fields=["start"], empty=False)
    return alt.Chart(d).mark_rule(color=GRAY).encode(
        x="start:T", opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
        tooltip=[alt.Tooltip("start:T", title="Half-hour from", format="%H:%M")]
        + [alt.Tooltip(f"{k}:Q", title=n, format=",.0f") for k, n in tips]).add_params(near)


def what_if_panel() -> None:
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
    return (band + line + hover(d, tips)).properties(height=340, background="transparent")


@st.cache_data
def history(modified: float) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, tuple[float, float]]:
    """Past half-hours; each method's daily error and cost; and the 95% range of WattIf's yearly saving against NESO."""
    r = pd.read_parquet(evidence.OUT)
    daily = lambda f: pd.DataFrame({n: f(*cols) for n, cols in evidence.METHODS.items()}).groupby(r.settlement_date)
    errors = daily(lambda forecast, _: evidence.error(r, r[forecast])).mean()
    costs = daily(lambda _, buy: evidence.cost(r, r[buy])).sum()
    saving = evidence.cost(r, r.neso) - evidence.cost(r, r.wattif_p75)
    return r, errors, costs, evidence.yearly_range(saving, r.settlement_date)


def bars(values: pd.Series, label, tip: str) -> alt.Chart:
    """One bar per method, lowest first, with its value written beside it."""
    c = values.sort_values().rename_axis("Method").reset_index(name="Value")
    c["Label"] = c.Value.map(label)
    y = alt.Y("Method:N", title=None, sort=c.Method.tolist(), axis=alt.Axis(labelLimit=200, ticks=False, domain=False))
    top, low = c.Value.max(), c.Value.min()
    pad = c.Value.abs().max() * 0.25
    x = alt.X("Value:Q", axis=None, scale=alt.Scale(domain=[min(0, low) - (pad if low < 0 else 0), max(0, top) + pad]))
    bar = alt.Chart(c).mark_bar(height=18, cornerRadiusEnd=4).encode(
        x=x, y=y, color=alt.condition("datum.Method == 'WattIf'", alt.value(BLUE), alt.value(GRAY)),
        tooltip=["Method", alt.Tooltip("Label:N", title=tip)])
    text = lambda test, **k: alt.Chart(c).transform_filter(test).mark_text(color=INK, **k).encode(x=x, y=y, text="Label:N")
    return (bar + text("datum.Value >= 0", align="left", dx=5) + text("datum.Value < 0", align="right", dx=-5)).properties(height=140, background="transparent")


def percent(v: float) -> str:
    return f"{v:.1%}"


def money(v: float) -> str:
    """Pounds, in millions from £0.1m up."""
    return f"{'−' if v < 0 else ''}£{abs(v) / 1e6:.2f}m" if abs(v) >= 1e5 else pounds(v)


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
    st.markdown("**So why use it?** NESO's forecast comes out at about 09:33. WattIf gives a number by 09:00, with a range around it. "
                "If you can wait for NESO's, use NESO's.")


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


@st.cache_data
def ranges() -> pd.DataFrame:
    """WattIf's likely range for every past half-hour."""
    bt = pd.read_parquet(PROCESSED / "backtest.parquet", columns=["settlement_date", "settlement_period", "weather", "cq10", "cq90"])
    return bt[bt.weather == "forecast"].drop(columns=["weather"])


# ---------- the page ----------

def card(title: str, name: str, note: str = "", **kw):
    """A titled panel."""
    box = st.container(border=True, key=f"card-{name}", **kw)
    box.markdown(f"#### {title}")
    if note:
        box.caption(note)
    return box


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
        st.info(f"This is an example day, {nice(date)}. Tomorrow appears here after `uv run wattif-tomorrow` (08:00 to 09:00 UK time).")
    elif date <= today:
        st.warning(f"This is the latest recommendation, {nice(date)}. Tomorrow appears here after `uv run wattif-tomorrow` (08:00 to 09:00 UK time).")

    base, base_paths = imagine(*key, 0, 0, 0)
    change = tuple(st.session_state.get(k, 0) for k in ("temp", "sun", "wind"))
    now, paths = imagine(*key, *change)
    totals = base_paths.sum(axis=1)
    buy = log.recommended_q.sum() if len(log) else base.buy.sum()
    d = pd.Timestamp(date)

    with st.container(border=True, key="card-answer"):
        a, b, c = st.columns(3)
        a.metric(f"Buy for {d:%A} {d.day} {d:%B}", f"{buy:,.0f} MWh")
        b.metric("People will probably use", f"{np.quantile(totals, 0.1) / 1000:.1f}k to {np.quantile(totals, 0.9) / 1000:.1f}k MWh",
                 help="8 in 10 of the 1,000 imagined days land in this range.")
        t = world(*key)[0]
        c.metric("Weather forecast", f"{t[t.settlement_date == date].temp_c_d2.mean():.0f} °C", help="Average over the day, weighted by where people live.")

    left, right = st.columns([3, 1])
    with left, card("How the day could go", "paths", f"Each grey line is one possible day. {DRAWN} of the 1,000 are drawn.", height="stretch"):
        if any(change):
            more = now.buy.sum() - base.buy.sum()
            st.markdown(f"With this weather, WattIf would buy **{now.buy.sum():,.0f} MWh**: "
                        f"**{abs(more):,.0f} MWh {'more' if more > 0 else 'less'}** ({more / base.buy.sum():+.1%}).")
        st.altair_chart(paths_chart(now, paths, base, date, any(change)), width="stretch")
    with right, card("What if the weather changes?", "whatif", height="stretch"):
        what_if_panel()
        st.caption("A rough guide. Only demand reacts: prices and this morning's demand stay as they are, and the range is untested for changed weather. The real recommendation stays the same.")

    if len(log):
        with card("Your decision", "decision", f"WattIf recommends buying {buy:,.0f} MWh for {nice(date)}."):
            decision(log, date)

    if not evidence.OUT.exists():
        st.info("No past results yet. Run `uv run wattif-decide` and then `uv run wattif-evidence`.")
        return
    r, errors, costs, gap = history(evidence.OUT.stat().st_mtime)
    with card("How well has WattIf done?", "record", f"Over {len(costs):,} past days. Shorter is better."):
        track_record(errors, costs, gap)
    with card("Check any past day", "past"):
        past_day(r, errors, costs)
    st.caption(STAND_INS)


st.set_page_config(page_title="WattIf", page_icon="⚡", layout="wide")
st.html(f'<style>[class*="st-key-card-"] {{background: {CARD}}} .block-container {{padding-top: 2.5rem; max-width: 1200px}}</style>')
st.title("WattIf")
st.markdown("How much electricity should a supplier buy for tomorrow? WattIf imagines 1,000 possible days and picks an amount.")
control_room()
