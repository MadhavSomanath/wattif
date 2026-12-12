"""Parts shared by the dashboard pages in app/."""
import datetime as dt
from contextlib import closing
from typing import NamedTuple

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from . import blend, evidence, ledger, live
from .decide import SHARE
from .ingest.calendar import settlement_calendar
from .ingest.fetch import DATA
from .live import UK

BLUE, ORANGE, GRAY, INK, CARD, GREEN, AMBER = "#4c9aff", "#e07b3c", "#9aa4b0", "#e8ecf1", "#1a2028", "#199e70", "#c98500"  # the theme is in .streamlit/config.toml
NESO = "NESO's forecast"
MWH = 0.5 * SHARE  # national MW to the supplier's MWh per half-hour
PROCESSED = DATA / "processed"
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


def percent(v: float) -> str:
    return f"{v:.1%}"


def money(v: float) -> str:
    """Pounds, in millions from £0.1m up."""
    return f"{'−' if v < 0 else ''}£{abs(v) / 1e6:.2f}m" if abs(v) >= 1e5 else pounds(v)


def card(title: str, name: str, note: str = "", info: str | None = None, **kw):
    """A titled panel. `note` is always shown; `info` waits behind a question mark."""
    box = st.container(border=True, key=f"card-{name}", **kw)
    box.markdown(f"#### {title}", help=info)
    if note:
        box.caption(note)
    return box


# ---------- data ----------

def live_log() -> pd.DataFrame:
    """The latest live recommendation, with any decision made on it."""
    with closing(ledger.connect(ledger.DB)) as con:
        return pd.read_sql("SELECT * FROM log WHERE mode = 'live' AND target_date = "
                           "(SELECT max(target_date) FROM decisions WHERE mode = 'live') ORDER BY period", con)


@st.cache_resource(show_spinner="Getting the model ready. The first time each month takes about a minute.")
def world(date: str, version: str, source: str, modified: float, blended: bool):
    """Everything needed to imagine `date`. `modified` refreshes it when the table behind it changes."""
    t, bt = pd.read_parquet(source), pd.read_parquet(PROCESSED / "backtest.parquet")
    sim, past = live.simulator(t, bt, date), None
    if blended:
        past = blend.history(bt, t)
        sim = blend.simulator(sim, past, t)
    return t, bt, live.saved_models(t, date, version), sim, past


@st.cache_data(max_entries=200, show_spinner=False)
def imagine(date: str, version: str, source: str, modified: float, blended: bool, temp: int, sun: int, wind: int) -> tuple[pd.DataFrame, np.ndarray]:
    """The forecast, purchase and 1,000 paths for `date` under changed weather, in the supplier's MWh."""
    t, bt, models, sim, past = world(date, version, source, modified, blended)
    alone = live.forecast(live.what_if(t, date, temp, sun / 100, wind / 100), bt, date, models)
    real = live.forecast(t, bt, date, models).cq50.to_numpy() if blended else None
    day, paths = live.decide_day(sim, blend.forecast(alone, t, bt, past, date, real) if blended else alone)
    out = pd.DataFrame({"period": day.settlement_period, "middle": day.cq50 * MWH, "buy": day.wattif_p75 * MWH})
    if blended:
        out = out.assign(alone=alone.cq50.to_numpy() * MWH, neso=day.neso_0900 * MWH, share=day.share)
    return out, paths * MWH


def live_decisions() -> pd.DataFrame:
    """One row per live day, newest first. Totals stay empty until every half-hour has them."""
    with closing(ledger.connect(ledger.DB)) as con:
        log = pd.read_sql("SELECT * FROM log WHERE mode = 'live'", con)
    whole = lambda s: s.sum(min_count=len(s))
    g = log.groupby("target_date")
    return pd.DataFrame({
        "recommended": g.recommended_q.apply(whole), "bought": g.bought_q.apply(whole), "by": g.approver.first(),
        "changed": g.action.apply(lambda s: (s == "overridden").any()), "reason": g.override_reason.first(),
        "used": g.outcome_demand.apply(whole), "cost": g.cost_vs_perfect.apply(whole),
    }).sort_index(ascending=False).reset_index()


class Day(NamedTuple):
    """The day on screen: tomorrow if it has a live recommendation, else the latest one, else an example."""
    date: str
    log: pd.DataFrame  # its rows in the decision log; empty for an example day
    key: tuple  # arguments for world() and imagine()

    @property
    def example(self) -> bool:
        return self.log.empty

    @property
    def decided(self) -> bool:
        return self.log.action.notna().any()

    @property
    def blended(self) -> bool:
        """Whether NESO's forecast is part of this recommendation."""
        return self.key[-1]


def current_day() -> Day:
    built = [PROCESSED / f for f in ("halfhourly.parquet", "backtest.parquet")]
    if not all(f.exists() for f in built):
        st.info("No data yet. Run `uv run wattif-pull`, `wattif-build` and `wattif-backtest`.")
        st.stop()
    log = live_log()
    if len(log) and live.TABLE.exists():
        date, source = log.target_date[0], live.TABLE
    else:
        # the newest day can lack weather for its last half-hour, so take the one before
        date = sorted(pd.read_parquet(built[1], columns=["settlement_date"]).settlement_date.unique())[-2]
        log, source = log.iloc[:0], built[0]
    try:
        version = ledger.model_version()
    except SystemExit as e:  # model code has uncommitted changes, so no version to name
        st.error(str(e))
        st.stop()
    if log.empty:
        st.info(f"This is an example day, {nice(date)}. Tomorrow appears here after `uv run wattif-tomorrow` (08:00 to 09:00 UK time).")
    elif date <= live.uk_today().isoformat():
        st.warning(f"This is the latest recommendation, {nice(date)}. Tomorrow appears here after `uv run wattif-tomorrow` (08:00 to 09:00 UK time).")
    if log.empty:
        blended = pd.read_parquet(source, columns=["settlement_date", "neso_0900"])[lambda x: x.settlement_date == date].neso_0900.notna().all()
    else:
        blended = log.model_version.iloc[0].endswith(live.BLENDED)
    return Day(date, log, (date, version, str(source), source.stat().st_mtime, bool(blended)))


class Headline(NamedTuple):
    """The real recommendation for the day on screen, with what puts it in context. MWh."""
    buy: np.ndarray  # per half-hour, as WattIf recommended it
    paths: np.ndarray
    low: float
    high: float
    last_week: np.ndarray
    last_week_date: str

    @property
    def against_last_week(self) -> float:
        return self.buy.sum() / self.last_week.sum() - 1


def headline(day: Day) -> Headline:
    t = world(*day.key)[0]
    base, paths = imagine(*day.key, 0, 0, 0)
    before = str((pd.Timestamp(day.date) - pd.Timedelta(days=7)).date())
    # a clock-change day has 46 or 50 half-hours, so line last week up by period
    used = base.period.map(t[t.settlement_date == before].set_index("settlement_period").demand_outturn * MWH).ffill().to_numpy()
    buy = base.buy.to_numpy() if day.example else day.log.recommended_q.to_numpy()
    return Headline(buy, paths, *np.quantile(paths.sum(axis=1), [0.1, 0.9]), used, before)



@st.cache_data
def history(modified: float) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, tuple[float, float]]:
    """Past half-hours; each method's daily error and cost; and the 95% range of WattIf's yearly saving against NESO."""
    r = pd.read_parquet(evidence.OUT)
    daily = lambda f: pd.DataFrame({n: f(*cols) for n, cols in evidence.METHODS.items()}).groupby(r.settlement_date)
    errors = daily(lambda forecast, _: evidence.error(r, r[forecast])).mean()
    costs = daily(lambda _, buy: evidence.cost(r, r[buy])).sum()
    saving = evidence.cost(r, r.neso) - evidence.cost(r, r.blend_buy)
    return r, errors, costs, evidence.yearly_range(saving, r.settlement_date)


def past_results():
    """history(), or a note on how to make it."""
    if not evidence.OUT.exists():
        st.info("No past results yet. Run `uv run wattif-decide`, `wattif-blend` and then `wattif-evidence`.")
        st.stop()
    return history(evidence.OUT.stat().st_mtime)


# ---------- charts ----------

def hover(d: pd.DataFrame, tips: list[tuple[str, str]]) -> alt.Chart:
    """A vertical line that follows the pointer and lists the values at that half-hour."""
    near = alt.selection_point(nearest=True, on="pointerover", fields=["start"], empty=False)
    return alt.Chart(d).mark_rule(color=GRAY).encode(
        x="start:T", opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
        tooltip=[alt.Tooltip("start:T", title="Half-hour from", format="%H:%M")]
        + [alt.Tooltip(f"{k}:Q", title=n, format=",.0f") for k, n in tips]).add_params(near)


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
