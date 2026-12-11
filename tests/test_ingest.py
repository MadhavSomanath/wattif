import pandas as pd

from wattif.ingest.calendar import day_flags, settlement_calendar
from wattif.table import clean_days


def test_calendar_clock_changes():
    cal = settlement_calendar("2024-03-30", "2024-10-28")
    n = cal.groupby("settlement_date").size()
    assert n["2024-03-31"] == 46 and n["2024-10-27"] == 50 and n["2024-06-01"] == 48
    assert not cal.duplicated(["settlement_date", "settlement_period"]).any()
    # period 1 starts at local midnight: 23:00 UTC the day before in summer
    first = cal[(cal.settlement_date == "2024-06-01") & (cal.settlement_period == 1)].start_utc.iloc[0]
    assert first == pd.Timestamp("2024-05-31 23:00", tz="UTC")


def test_clean_days_drops_misaligned_keeps_short():
    cal = settlement_calendar("2022-10-29", "2022-10-31")
    rows = []
    for d, n in [("2022-10-29", 48), ("2022-10-31", 48)]:
        rows += [(d, p) for p in range(1, n + 1)]
    # NESO's real 2022-10-30: 48 rows on a 50-period day, periods 2 and 3 doubled, 21-22 missing
    rows += [("2022-10-30", p) for p in [1, 2, 2, 3, 3] + list(range(4, 21)) + list(range(23, 49))]
    rows = [r for r in rows if r != ("2022-10-31", 7)]  # a plain gap on a normal day
    df = pd.DataFrame(rows, columns=["settlement_date", "settlement_period"])
    kept, bad = clean_days(df, cal)
    assert bad == ["2022-10-30"]
    assert set(kept.settlement_date) == {"2022-10-29", "2022-10-31"}
    assert (kept.settlement_date == "2022-10-31").sum() == 47


def test_day_flags():
    f = day_flags(pd.Series(["2025-12-25", "2025-08-04", "2025-08-25", "2025-07-01"])).set_index("settlement_date")
    assert f.loc["2025-12-25", "is_bank_holiday_ew"] and f.loc["2025-12-25", "is_christmas_period"]
    assert f.loc["2025-08-04", "is_bank_holiday_sct"] and not f.loc["2025-08-04", "is_bank_holiday_ew"]
    assert f.loc["2025-08-25", "is_bank_holiday_ew"] and not f.loc["2025-08-25", "is_bank_holiday_sct"]
    assert not f.loc["2025-07-01"].filter(like="is_").any()
