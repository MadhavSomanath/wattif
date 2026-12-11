"""Settlement calendar: one row per (settlement_date, settlement_period), plus day flags."""
import holidays
import pandas as pd

UK = "Europe/London"


def settlement_calendar(start: str, end: str) -> pd.DataFrame:
    """Every half-hour from local midnight of `start` to local midnight after `end`.

    Clock-change days come out with 46 or 50 periods because local days are 23 or 25 hours long.
    """
    t0 = pd.Timestamp(start, tz=UK)
    t1 = pd.Timestamp(end, tz=UK) + pd.Timedelta(days=1)
    starts = pd.date_range(t0.tz_convert("UTC"), t1.tz_convert("UTC"), freq="30min", inclusive="left")
    local_date = starts.tz_convert(UK).strftime("%Y-%m-%d")
    cal = pd.DataFrame({"settlement_date": local_date, "start_utc": starts})
    cal["settlement_period"] = cal.groupby("settlement_date").cumcount() + 1
    cal["periods_in_day"] = cal.groupby("settlement_date")["settlement_period"].transform("max")
    return cal[["settlement_date", "settlement_period", "start_utc", "periods_in_day"]]


def day_flags(dates: pd.Series) -> pd.DataFrame:
    """Bank holidays (England & Wales, Scotland) and the Christmas to New Year period."""
    d = pd.to_datetime(pd.Series(dates.unique()))
    years = range(d.dt.year.min(), d.dt.year.max() + 1)
    ew = holidays.country_holidays("GB", subdiv="ENG", years=years)
    sc = holidays.country_holidays("GB", subdiv="SCT", years=years)
    return pd.DataFrame({
        "settlement_date": d.dt.strftime("%Y-%m-%d"),
        "is_bank_holiday_ew": [x.date() in ew for x in d],
        "is_bank_holiday_sct": [x.date() in sc for x in d],
        "is_christmas_period": ((d.dt.month == 12) & (d.dt.day >= 24)) | ((d.dt.month == 1) & (d.dt.day <= 2)),
        "day_of_week": d.dt.day_of_week,
    })
