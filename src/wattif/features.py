"""Features for forecasting day D, using only what is known by 09:00 on D-1 (pitfall P11).

What is known at 09:00 on D-1:
- Demand for every half-hour up to the end of D-2, so lags of 2+ days are safe.
- Demand for the morning of D-1: Elexon publishes each half-hour as it ends, so periods 1-16 (to 08:00
  local) are used, leaving an hour's margin. Every one since Jan 2024 was out by 09:00. NESO's own file
  carries the same figures but is updated once a day at about 09:15.
- Calendar facts for D (day of week, bank holidays).
- Weather forecasts issued before 09:00 D-1. The 2-day-ahead run (`*_d2`) for any hour of D was
  issued 48 h before it, so before 09:00 on D-1 for every hour of D. The 1-day-ahead run is not.
- Embedded solar and wind capacity are published with a 21-day delay, so they are taken from 28 days back.
"""
import numpy as np
import pandas as pd

WEATHER = ["temp_c", "solar_wm2", "cloud_cover", "wind_kmh"]
WEEKS_BACK = (7, 14, 21, 28)
MORNING_PERIODS = 16  # D-1 periods known at 09:00, with an hour to spare
FEATURES = [
    "settlement_period", "day_of_week", "day_of_year", "is_bank_holiday_ew", "is_christmas_period",
    "christmas_day_no",
    "lag_2d", "lag_7d", "base_4w", "morning_d1", "morning_change", "temp_c", "solar_wm2",
    "cloud_cover", "wind_kmh", "temp_day_mean", "solar_capacity_28d", "wind_capacity_28d",
    "solar_mw_est", "solar_change_mw",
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
    # 0 on 24 Dec ... 9 on 2 Jan, else -1: each Christmas day behaves differently, one flag is too coarse
    season = df["date"].dt.year - (df["date"].dt.month == 1)  # early January belongs to last year's Christmas
    xmas = (df["date"] - pd.to_datetime(season.astype(str) + "-12-24")).dt.days
    df["christmas_day_no"] = np.where(df["is_christmas_period"].astype(bool), xmas, -1)

    by_key = df.set_index(["date", "settlement_period"])["y"]

    def lag(days: int, series: pd.Series = by_key) -> np.ndarray:
        key = pd.MultiIndex.from_arrays([df["date"] - pd.Timedelta(days=days), df["settlement_period"]])
        return series.reindex(key).to_numpy()

    df["lag_2d"] = lag(2)
    # Plain look-backs in MW, holidays included: the naive baselines (P10), not model inputs.
    df["last_week"] = lag(7)
    df["avg_4_weeks"] = pd.DataFrame({d: lag(d) for d in WEEKS_BACK}).mean(axis=1).to_numpy()

    # The model's look-backs skip holidays: 8 Jan 2025 was compared with New Year's Day and forecast
    # 3.8 GW low. lag_7d is the most recent ordinary same weekday, up to 4 weeks back.
    holiday = df.groupby("date")[["is_bank_holiday_ew", "is_christmas_period"]].max().astype(bool).any(axis=1)
    ordinary = ~df["date"].map(holiday).to_numpy()

    def last_ordinary(series: pd.Series) -> np.ndarray:
        return pd.DataFrame({d: lag(d, series.where(ordinary)) for d in WEEKS_BACK}).bfill(axis=1)[7].to_numpy()

    df["lag_7d"] = last_ordinary(by_key)
    df["base_4w"] = pd.DataFrame({d: lag(d, by_key.where(ordinary)) for d in WEEKS_BACK}).mean(axis=1).to_numpy()

    # Level: mean demand over the 28 days ending D-2. The target is demand divided by this, so the
    # model learns shape, not the long-run fall in demand that trees cannot extrapolate (P3).
    daily = df.groupby("date")["y"].mean()
    level = daily.rolling(28, min_periods=20).mean().shift(2, freq="D")
    df["level"] = df["date"].map(level)
    for c in ["lag_2d", "lag_7d", "base_4w"]:
        df[c] = df[c] / df["level"]

    # Morning of D-1 against the last ordinary same-weekday morning: catches a shift lags of 2+ days miss.
    morning = df[df["settlement_period"] <= MORNING_PERIODS].groupby("date")["y"].mean()
    df["morning_d1"] = df["date"].map(morning.shift(1, freq="D")) / df["level"]
    ordinary_morning = morning.where(~holiday)
    before = pd.DataFrame({d: ordinary_morning.shift(d + 1, freq="D") for d in WEEKS_BACK}).bfill(axis=1)[7]
    df["morning_change"] = df["date"].map(morning.shift(1, freq="D") / before)

    for kind in ("solar", "wind"):
        cap = t.groupby("settlement_date")[f"embedded_{kind}_capacity_mw"].max()
        cap.index = pd.to_datetime(cap.index)
        df[f"{kind}_capacity_28d"] = df["date"].map(cap.shift(28, freq="D"))

    src = [f"{w}_d2" for w in WEATHER] if forecast_weather else WEATHER
    for w, s in zip(WEATHER, src):
        df[w] = t[s].to_numpy()
    df["temp_day_mean"] = df.groupby("date")["temp_c"].transform("mean")

    # Rough embedded solar output (sunshine x capacity), and its change since the day
    # behind lag_7d, which carries that day's sunshine inside it; this lets the model net it out.
    # That day uses actual weather: ERA5 lags about 5 days, so D-7 is available at 09:00 on D-1.
    solar_actual = pd.Series(t["solar_wm2"].to_numpy(), index=by_key.index)
    df["solar_mw_est"] = df["solar_wm2"] * df["solar_capacity_28d"] / 1000
    df["solar_change_mw"] = df["solar_mw_est"] - last_ordinary(solar_actual) * df["solar_capacity_28d"] / 1000
    df["ratio"] = df["y"] / df["level"]
    return df
