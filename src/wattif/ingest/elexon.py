"""Elexon Insights API (§5.4): system (imbalance) prices, the Market Index (MID), live demand and NESO's live forecast."""
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pandas as pd

from .fetch import TODAY, get, latest, raw_dir, stamped

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
SP_FIRST = dt.date(2015, 11, 6)  # single imbalance price from here (§14.1)
MID_FIRST_YEAR = 2016  # MID starts 2016-09-12
SP_DIR = raw_dir("elexon", "system-prices")
MID_DIR = raw_dir("elexon", "market-index")
DEMAND_DIR = raw_dir("elexon", "demand-outturn")
NDF_DIR = raw_dir("elexon", "ndf")
NDF_FIRST = dt.date(2024, 3, 1)  # first day tested with forecast weather
UK = ZoneInfo("Europe/London")


def _pull_day(day: str) -> None:
    r = get(f"{BASE}/balancing/settlement/system-prices/{day}", {"format": "json"})
    stamped(SP_DIR, day, "json").write_text(r.text)


def pull() -> None:
    yesterday = dt.date.fromisoformat(TODAY) - dt.timedelta(days=1)
    # shortcut: a day already on disk is not re-pulled, so later settlement-run revisions are missed;
    # delete the day's file (or add a refresh window) once revisions are measured.
    done = {p.name[:10] for p in SP_DIR.glob("*.json")}
    days = [d for d in ((SP_FIRST + dt.timedelta(n)).isoformat() for n in range((yesterday - SP_FIRST).days + 1))
            if d not in done]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(_pull_day, days))
    for year in range(MID_FIRST_YEAR, yesterday.year + 1):
        name = f"mid_{year}"
        if year < yesterday.year and latest(MID_DIR, name):
            continue
        r = get(f"{BASE}/datasets/MID/stream", {"from": f"{year}-01-01T00:00Z", "to": f"{year + 1}-01-01T00:00Z"})
        stamped(MID_DIR, name, "json").write_text(r.text)
    week = (dt.date.fromisoformat(TODAY) - dt.timedelta(days=6)).isoformat()  # the API allows 7 days per call
    r = get(f"{BASE}/demand/outturn", {"settlementDateFrom": week, "settlementDateTo": TODAY, "format": "json"})
    stamped(DEMAND_DIR, "last_week", "json").write_text(r.text)
    have = {p.name[:10] for p in NDF_DIR.glob("*.json")}
    if history := latest(NDF_DIR, "history"):  # 2024-03-01 to 2026-12-10, pulled in one go
        have |= {r["settlementDate"] for r in json.loads(history.read_text())}
    tomorrow = dt.date.fromisoformat(TODAY) + dt.timedelta(days=1)
    missing = [d for d in ((NDF_FIRST + dt.timedelta(n)).isoformat() for n in range((tomorrow - NDF_FIRST).days)) if d not in have]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(pull_neso_forecast, [*missing, tomorrow.isoformat()]))


def pull_neso_forecast(day: str) -> None:
    """NESO's forecast for `day` as shown between 08:00 and 08:59 UK the day before. Writes nothing if none is out.

    NESO publishes 05:00 onwards at 08:45; 00:00 to 05:00 comes from its half-hourly updates.
    """
    before = dt.date.fromisoformat(day) - dt.timedelta(days=1)
    at = lambda minute: dt.datetime.combine(before, dt.time(8, minute), UK).astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%MZ")
    r = get(f"{BASE}/datasets/NDF", {"publishDateTimeFrom": at(0), "publishDateTimeTo": at(59), "format": "json"})
    if any(row["settlementDate"] == day for row in r.json()["data"]):
        stamped(NDF_DIR, day, "json").write_text(r.text)


def load_neso_forecast() -> pd.DataFrame:
    """The last version of NESO's forecast shown by 09:00 UK on D-1."""
    rows = []
    for f in sorted(NDF_DIR.glob("*.json")):
        data = json.loads(f.read_text())
        rows += data if isinstance(data, list) else data["data"]
    df = pd.DataFrame(rows)
    uk = pd.to_datetime(df.publishTime).dt.tz_convert(UK)
    day_before = uk.dt.strftime("%Y-%m-%d") == (pd.to_datetime(df.settlementDate) - pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    df = df[day_before & (uk.dt.hour < 9)].sort_values("publishTime")
    return df.rename(columns={"settlementDate": "settlement_date", "settlementPeriod": "settlement_period", "demand": "neso_0900"})[
        ["settlement_date", "settlement_period", "neso_0900"]].drop_duplicates(["settlement_date", "settlement_period"], keep="last")


def load_system_prices() -> pd.DataFrame:
    rows = []
    for f in sorted(SP_DIR.glob("*.json")):
        rows += json.loads(f.read_text()).get("data", [])
    df = pd.DataFrame(rows).rename(columns={
        "settlementDate": "settlement_date", "settlementPeriod": "settlement_period",
        "systemSellPrice": "system_price", "netImbalanceVolume": "niv_mwh",
    })
    # Same day pulled twice keeps the later pull.
    return df[["settlement_date", "settlement_period", "system_price", "niv_mwh"]].drop_duplicates(
        ["settlement_date", "settlement_period"], keep="last")


def load_recent_demand() -> pd.DataFrame:
    """National demand for the last week, published as each half-hour ends.

    Identical to NESO's Demand_Outturn on all 51,600 half-hours from Jan 2024 to 10 Dec 2026, but NESO's
    file is updated once a day at about 09:15, too late for the 09:00 decision.
    """
    df = pd.DataFrame(json.loads(latest(DEMAND_DIR, "last_week").read_text())["data"])
    return df.rename(columns={"settlementDate": "settlement_date", "settlementPeriod": "settlement_period",
                              "initialDemandOutturn": "live_demand"})[["settlement_date", "settlement_period", "live_demand"]]


def load_market_index() -> pd.DataFrame:
    names = sorted({p.name.split("_pulled-")[0] for p in MID_DIR.glob("mid_*")})
    df = pd.DataFrame([r for n in names for r in json.loads(latest(MID_DIR, n).read_text())])
    df = df[(df["dataProvider"] == "APXMIDP") & (df["volume"] > 0)]  # zero volume = no trades = missing
    df = df.rename(columns={"settlementDate": "settlement_date", "settlementPeriod": "settlement_period",
                            "price": "mid_price", "volume": "mid_volume_mwh"})
    return df[["settlement_date", "settlement_period", "mid_price", "mid_volume_mwh"]].drop_duplicates(
        ["settlement_date", "settlement_period"], keep="last")
