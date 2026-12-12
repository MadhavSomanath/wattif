"""What happened around Britain on past days, for the map only: generation and cables (Elexon), and an estimate of
each region's generation mix (Carbon Intensity API, CC BY 4.0). None of it is published before the decision, so
the model never reads it.
"""
import gzip
import json

import pandas as pd

from .fetch import get, latest, raw_dir, stamped

FUEL = "https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELHH/stream"
REGION = "https://api.carbonintensity.org.uk/regional/intensity"
FUEL_DIR, REGION_DIR = raw_dir("elexon-fuel"), raw_dir("carbon-intensity")


def _chunks(start: str, end: str, days: int) -> list[tuple[str, str]]:
    firsts = pd.date_range(start, end, freq=f"{days}D")
    return [(str(d.date()), str(min(d + pd.Timedelta(days=days - 1), pd.Timestamp(end)).date())) for d in firsts]


def pull(start: str, end: str) -> None:
    for a, b in _chunks(start, end, 60):
        if not latest(FUEL_DIR, f"fuel_{a}_{b}"):
            r = get(FUEL, {"settlementDateFrom": a, "settlementDateTo": b})
            stamped(FUEL_DIR, f"fuel_{a}_{b}", "json.gz").write_bytes(gzip.compress(r.content))
    # the API refuses more than 14 days, and stops at New Year when a request crosses it
    years = range(int(start[:4]), int(end[:4]) + 1)
    for a, b in [c for y in years for c in _chunks(max(start, f"{y}-01-01"), min(end, f"{y}-12-31"), 13)]:
        if not latest(REGION_DIR, f"region_{a}_{b}"):
            # an hour early, because a British summer day starts at 23:00 UTC
            since = f"{a}T00:00Z" if a.endswith("-01-01") else f"{(pd.Timestamp(a) - pd.Timedelta(days=1)).date()}T23:00Z"
            r = get(f"{REGION}/{since}/{b}T23:59Z", {})
            stamped(REGION_DIR, f"region_{a}_{b}", "json.gz").write_bytes(gzip.compress(r.content))


def _read(folder, stem: str) -> list:
    names = sorted({p.name.split("_pulled-")[0] for p in folder.glob(f"{stem}_*")})
    return [json.loads(gzip.decompress(latest(folder, n).read_bytes())) for n in names]


def load_fuel() -> pd.DataFrame:
    """MW by fuel and cable, indexed by half-hour start (UTC). Cables are positive when Britain imports."""
    f = pd.concat([pd.DataFrame(x) for x in _read(FUEL_DIR, "fuel")], ignore_index=True)
    f = f.sort_values("publishTime").drop_duplicates(["startTime", "fuelType"], keep="last")
    f["start_utc"] = pd.to_datetime(f.startTime, utc=True)
    return f.pivot(index="start_utc", columns="fuelType", values="generation")


def load_wind_share() -> pd.DataFrame:
    """Wind's estimated % of each region's electricity (columns are the API's region ids), by half-hour start (UTC)."""
    rows = {}
    for x in _read(REGION_DIR, "region"):
        for h in x["data"]:
            rows[h["from"]] = {g["regionid"]: next((m["perc"] for m in g["generationmix"] if m["fuel"] == "wind"), None)
                               for g in h["regions"] if g["regionid"] <= 14}
    out = pd.DataFrame.from_dict(rows, orient="index")
    out.index = pd.to_datetime(out.index, utc=True)
    return out.sort_index()
