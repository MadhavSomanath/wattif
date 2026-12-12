"""Elexon Insights API (§5.4): system (imbalance) prices, the Market Index (MID) and live demand."""
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .fetch import TODAY, get, latest, raw_dir, stamped

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
SP_FIRST = dt.date(2015, 11, 6)  # single imbalance price from here (§14.1)
MID_FIRST_YEAR = 2016  # MID starts 2016-09-12
SP_DIR = raw_dir("elexon", "system-prices")
MID_DIR = raw_dir("elexon", "market-index")
DEMAND_DIR = raw_dir("elexon", "demand-outturn")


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
    file is updated once a day at about 09:15, after the 09:00 decision.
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
