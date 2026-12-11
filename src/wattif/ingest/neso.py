"""NESO: historic demand (§5.1, one CSV per year) and day-ahead forecast performance (§5.2)."""
import re

import pandas as pd

from .fetch import TODAY, get, latest, raw_dir, stamped

API = "https://api.neso.energy/api/3/action/package_show"
HISTORIC = "historic-demand-data"
PERF = "day-ahead-half-hourly-demand-forecast-performance"
FIRST_YEAR = 2009
DIR = raw_dir("neso")


def pull() -> None:
    this_year = int(TODAY[:4])
    for r in get(API, {"id": HISTORIC}).json()["result"]["resources"]:
        m = re.search(r"(20\d\d)", r["name"])
        if not m or int(m[1]) < FIRST_YEAR:
            continue
        year = int(m[1])
        name = f"demanddata_{year}"
        # Past years are re-pulled only if missing; revisions to them are caught by a manual re-pull.
        if year < this_year - 1 and latest(DIR, name):
            continue
        stamped(DIR, name, "csv").write_bytes(get(r["url"]).content)
    url = get(API, {"id": PERF}).json()["result"]["resources"][0]["url"]
    stamped(DIR, "forecast_performance", "csv").write_bytes(get(url).content)


def load_historic() -> pd.DataFrame:
    files = sorted({latest(DIR, p.name.split("_pulled-")[0]) for p in DIR.glob("demanddata_*")})
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    if "FORECAST_ACTUAL_INDICATOR" in df:  # only the 2026 file has it (§14.1)
        df = df[df["FORECAST_ACTUAL_INDICATOR"].fillna("A") == "A"]
    df["settlement_date"] = pd.to_datetime(df["SETTLEMENT_DATE"], format="mixed").dt.strftime("%Y-%m-%d")
    keep = {
        "SETTLEMENT_PERIOD": "settlement_period", "ND": "nd", "TSD": "tsd",
        "EMBEDDED_WIND_GENERATION": "embedded_wind_mw", "EMBEDDED_WIND_CAPACITY": "embedded_wind_capacity_mw",
        "EMBEDDED_SOLAR_GENERATION": "embedded_solar_mw", "EMBEDDED_SOLAR_CAPACITY": "embedded_solar_capacity_mw",
    }
    return df.rename(columns=keep)[["settlement_date", *keep.values()]]


def load_performance() -> pd.DataFrame:
    df = pd.read_csv(latest(DIR, "forecast_performance"), encoding="utf-8-sig")
    # Key on Date + Settlement_Period only: Datetime and Publish_Datetime carry a false "Z" (§14.1).
    return df.rename(columns={
        "Date": "settlement_date", "Settlement_Period": "settlement_period",
        "Demand_Outturn": "demand_outturn", "Demand_Forecast": "neso_forecast",
        "TRIAD_Avoidance_Estimate": "triad_estimate",
    })[["settlement_date", "settlement_period", "demand_outturn", "neso_forecast", "triad_estimate"]]
