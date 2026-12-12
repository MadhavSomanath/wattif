"""Write the files the public map (site/) reads: one per tested day, with each weather change worked out beforehand.

The page only displays these numbers. They are for the whole of Britain, in GW, so no market share is involved.
The first run takes about 20 minutes, because each month's model is trained again; later runs reuse them.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import blend, evidence, ledger, live
from .ingest import places, weather
from .ingest.fetch import DATA, latest
from .simulate import Simulator

SITE = Path("site/data")
CHANGES = {"real": {}, "cold": {"temp": -5}, "warm": {"temp": 5}, "sunny": {"sun": 0.5}, "grey": {"sun": -0.5}, "windy": {"wind": 0.5}}
CABLES = ["INTELEC", "INTEW", "INTFR", "INTGRNL", "INTIFA2", "INTIRL", "INTNED", "INTNEM", "INTNSL", "INTVKL"]
_w: dict = {}  # each worker's tables, loaded once


def gw(mw) -> list:
    """MW to GW with one decimal; None where missing, since JSON has no NaN."""
    return [None if pd.isna(v) else round(float(v) / 1000, 1) for v in mw]


def load_worker() -> None:
    t, bt = (pd.read_parquet(DATA / "processed" / f"{f}.parquet") for f in ("halfhourly", "backtest"))
    past, alone = blend.history(bt, t), Simulator(bt, t)
    _w.update(t=t, bt=bt, past=past, alone=alone, mixed=blend.simulator(alone, past, t), version=ledger.model_version(),
              score=pd.read_parquet(evidence.OUT), fuel=places.load_fuel(), wind=places.load_wind_share(),
              cities={c: weather._city_frame([latest(weather.DIR, f"forecast_{c}")]) for c in weather.CITIES})


def plans(date: str, tested: pd.DataFrame) -> dict:
    """How much to buy, and where 8 in 10 simulated days land, under the real forecast and each weather change."""
    t, bt = _w["t"], _w["bt"]
    models, real, out = live.saved_models(t, date, _w["version"]), None, {}
    for name, change in CHANGES.items():
        own = live.forecast(live.what_if(t, date, **change), bt, date, models)
        real = own.cq50.to_numpy() if real is None else real
        day = blend.forecast(own, t, bt, _w["past"], date, real)
        q, demand = live.decide_day(_w["alone"] if day is None else _w["mixed"], own if day is None else day)
        if not change:  # the page must show what the tested results show
            assert np.allclose(q.wattif_p75.to_numpy()[tested.settlement_period - 1], tested.blend_buy, atol=1), date
        out[name] = {"plan": gw(q.wattif_p75), "low": gw(np.quantile(demand, 0.1, axis=0)), "high": gw(np.quantile(demand, 0.9, axis=0)),
                     "total": round(float(q.wattif_p75.sum()) / 2000)}  # GWh over the day
    return out


def write_day(date: str) -> dict:
    """Writes one day's file and returns its line for the index."""
    r = _w["score"]
    r = r[r.settlement_date == date].sort_values("settlement_period")
    start = pd.DatetimeIndex(_w["t"][_w["t"].settlement_date == date].sort_values("settlement_period").start_utc)
    fuel, wind = _w["fuel"].reindex(start), _w["wind"].reindex(start)
    sky = {c: f.reindex(start.floor("h")) for c, f in _w["cities"].items()}
    share = {c: w / sum(x for *_, x in weather.CITIES.values()) for c, (*_, w) in weather.CITIES.items()}
    whole = lambda a: [None if pd.isna(v) else round(float(v)) for v in a]
    everywhere = lambda col: whole(sum(f[col].to_numpy() * share[c] for c, f in sky.items()))
    out = {"date": date, "times": [f"{x:%H:%M}" for x in start.tz_convert("Europe/London")], "what": plans(date, r),
           "used": gw(r.set_index("settlement_period").y.reindex(range(1, len(start) + 1))),
           "temp": {c: whole(f.temperature_2m_previous_day2) for c, f in sky.items()},
           "sun": everywhere("shortwave_radiation_previous_day2"), "breeze": everywhere("wind_speed_10m_previous_day2"),
           "cables": {c: gw(fuel[c]) for c in CABLES if c in fuel}, "wind": {str(c): whole(wind[c]) for c in wind}}
    (SITE / f"{date}.json").write_text(json.dumps(out, separators=(",", ":")))
    return {"date": date, "temp": round(float(np.nanmean([f.temperature_2m_previous_day2.mean() for f in sky.values()])), 1)}


def main() -> None:
    score, t = pd.read_parquet(evidence.OUT), pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    dates = sorted(score.settlement_date.unique())[:-1]  # the last day was tested before all its weather had arrived
    places.pull(dates[0], dates[-1])
    for month in sorted({d[:7] for d in dates}):
        print("model for", month, flush=True)
        live.saved_models(t, f"{month}-01", ledger.model_version())
    SITE.mkdir(parents=True, exist_ok=True)
    os.environ["OMP_NUM_THREADS"] = "1"  # one day per core, not every core per day
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2), initializer=load_worker) as pool:
        rows = list(pool.map(write_day, dates, chunksize=8))
    (SITE / "days.json").write_text(json.dumps(rows, separators=(",", ":")))
    print(f"wrote {len(rows)} days, {sum(p.stat().st_size for p in SITE.glob('*.json')) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
