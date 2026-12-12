"""Open-Meteo weather (§5.5, CC BY 4.0): actuals for training, day-before forecasts for honest scoring.

Two sources, kept apart on purpose (§14.1, Q3):
- Archive API (ERA5 reanalysis): actual weather, 2009 onward. Training only.
- Previous Runs API: the forecast as issued 1 and 2 days before each hour, from about 2024-03.
"""
import datetime as dt
import json

import pandas as pd

from .fetch import TODAY, get, latest, raw_dir, stamped

# shortcut: weights are rough 2021 built-up-area populations (millions); swap for a proper
# demand-weighted set if the temperature feature looks weak in Phase 2.
CITIES = {
    "london": (51.51, -0.13, 9.8),
    "birmingham": (52.48, -1.90, 2.9),
    "manchester": (53.48, -2.24, 2.7),
    "leeds": (53.80, -1.55, 1.8),
    "glasgow": (55.86, -4.25, 1.0),
    "cardiff": (51.48, -3.18, 0.45),
}
# shortcut: wind is population-weighted like the rest, though embedded wind farms sit mostly in
# rural Scotland and the north; use wind-farm sites if the wind feature looks weak.
VARS = ["temperature_2m", "shortwave_radiation", "cloud_cover", "wind_speed_10m"]
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
PREVIOUS = "https://previous-runs-api.open-meteo.com/v1/forecast"
FIRST_YEAR = 2009
FORECAST_FIRST = "2024-02-01"  # first day1 values appear in Feb-Mar 2024; earlier rows come back null
DIR = raw_dir("open-meteo")


def pull() -> None:
    today = dt.date.fromisoformat(TODAY)
    archive_end = today - dt.timedelta(days=6)  # ERA5 lags about 5 days
    for city, (lat, lon, _) in CITIES.items():
        for year in range(FIRST_YEAR, archive_end.year + 1):
            name = f"actual_{city}_{year}"
            done = latest(DIR, name)
            # a file pulled before a variable was added to VARS is pulled again
            if year < archive_end.year and done and all(v in done.read_text() for v in VARS):
                continue
            end = min(dt.date(year, 12, 31), archive_end).isoformat()
            r = get(ARCHIVE, {"latitude": lat, "longitude": lon, "start_date": f"{year}-01-01",
                              "end_date": end, "hourly": ",".join(VARS), "timezone": "GMT"})
            stamped(DIR, name, "json").write_text(r.text)
        hourly = [f"{v}_previous_day{n}" for v in VARS for n in (1, 2)]
        r = get(PREVIOUS, {"latitude": lat, "longitude": lon, "start_date": FORECAST_FIRST,
                           # past tomorrow's last hour, so its final half-hour can be interpolated
                           "end_date": (today + dt.timedelta(days=2)).isoformat(),
                           "hourly": ",".join(hourly), "timezone": "GMT"})
        stamped(DIR, f"forecast_{city}", "json").write_text(r.text)


def _city_frame(files) -> pd.DataFrame:
    parts = [pd.DataFrame(json.loads(f.read_text())["hourly"]) for f in files]
    df = pd.concat(parts, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.drop_duplicates("time").set_index("time")


def load() -> pd.DataFrame:
    """Population-weighted GB weather, hourly, indexed by UTC hour."""
    total = sum(w for *_, w in CITIES.values())
    out = None
    for city, (*_, w) in CITIES.items():
        actual = [latest(DIR, n) for n in sorted({p.name.split("_pulled-")[0] for p in DIR.glob(f"actual_{city}_*")})]
        df = _city_frame(actual).join(_city_frame([latest(DIR, f"forecast_{city}")]), how="outer")
        df = df * (w / total)
        # add() without fill_value keeps an hour missing (not under-weighted) if any city lacks it.
        out = df if out is None else out.add(df)
    out.columns = [c.replace("temperature_2m", "temp_c").replace("shortwave_radiation", "solar_wm2")
                   .replace("wind_speed_10m", "wind_kmh")
                   .replace("_previous_day", "_d") for c in out.columns]
    return out
