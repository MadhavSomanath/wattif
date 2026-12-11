"""Features for forecasting day D, using only what is known by 09:00 on D-1 (pitfall P11).

What is known at 09:00 on D-1:
- Demand for every half-hour up to the end of D-2 (NESO's outturn is near real time), so lags of
  2+ days are safe. D-1 itself is only partly known and is not used.
- Calendar facts for D (day of week, bank holidays).
- Weather forecasts issued before 09:00 D-1. The 2-day-ahead run (`*_d2`) for any hour of D was
  issued 48 h before it, so before 09:00 on D-1 for every hour of D. The 1-day-ahead run is not.
- Embedded solar capacity is published with a 21-day delay, so it is taken from 28 days back.
"""
import numpy as np
import pandas as pd

WEATHER = ["temp_c", "solar_wm2", "cloud_cover"]
FEATURES = [
    "settlement_period", "day_of_week", "day_of_year", "is_bank_holiday_ew", "is_christmas_period",
    "lag_2d", "lag_7d", "base_4w", "temp_c", "solar_wm2", "cloud_cover", "temp_day_mean",
    "solar_capacity_28d",
]


def target(t: pd.DataFrame) -> pd.Series:
    """NESO outturn where it exists (from Apr 2021), national demand before that (within 0.1%, §14.1)."""
    return t["demand_outturn"].fillna(t["nd"])


def build(t: pd.DataFrame, forecast_weather: bool) -> pd.DataFrame:
    """One row per half-hour with features, the level used to scale the target, and the target.

    forecast_weather=True uses the 2-day-ahead forecasts (honest); False uses actual weather
    (training, or a backtest labelled "with near-perfect weather").
    """
    df = t[["settlement_date", "settlement_period", "day_of_week", "is_bank_holiday_ew",
            "is_christmas_period", "neso_forecast"]].copy()
    df["date"] = pd.to_datetime(df["settlement_date"])
    df["y"] = target(t)
    df["day_of_year"] = df["date"].dt.day_of_year

    by_key = df.set_index(["date", "settlement_period"])["y"]

    def lag(days: int) -> np.ndarray:
        key = pd.MultiIndex.from_arrays([df["date"] - pd.Timedelta(days=days), df["settlement_period"]])
        return by_key.reindex(key).to_numpy()

    df["lag_2d"] = lag(2)
    df["lag_7d"] = lag(7)
    df["base_4w"] = pd.DataFrame({d: lag(d) for d in (7, 14, 21, 28)}).mean(axis=1).to_numpy()

    # Level: mean demand over the 28 days ending D-2. The target is demand divided by this, so the
    # model learns shape, not the long-run fall in demand that trees cannot extrapolate (P3).
    daily = df.groupby("date")["y"].mean()
    level = daily.rolling(28, min_periods=20).mean().shift(2, freq="D")
    df["level"] = df["date"].map(level)
    for c in ["lag_2d", "lag_7d", "base_4w"]:
        df[c] = df[c] / df["level"]

    cap = t.groupby("settlement_date")["embedded_solar_capacity_mw"].max()
    cap.index = pd.to_datetime(cap.index)
    df["solar_capacity_28d"] = df["date"].map(cap.shift(28, freq="D"))

    src = [f"{w}_d2" for w in WEATHER] if forecast_weather else WEATHER
    for w, s in zip(WEATHER, src):
        df[w] = t[s].to_numpy()
    df["temp_day_mean"] = df.groupby("date")["temp_c"].transform("mean")
    df["ratio"] = df["y"] / df["level"]
    return df
