"""Build the tidy half-hourly table and its data report.

One row per (settlement_date, settlement_period), 2009 to yesterday. Every source is checked per day
against the settlement calendar; a day whose periods don't match (for example NESO's broken
2022-10-30) is dropped for that source and listed in the report.
"""
import datetime as dt
from pathlib import Path

import pandas as pd

from .ingest import elexon, neso, weather
from .ingest.calendar import day_flags, settlement_calendar
from .ingest.fetch import DATA, TODAY

KEY = ["settlement_date", "settlement_period"]
START = "2009-01-01"
REPORT = Path("docs/data-report.md")


def clean_days(df: pd.DataFrame, cal: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Keep only days whose periods are exactly 1..n for that day, with no duplicates."""
    df = df.astype({"settlement_period": int})
    got = df.groupby("settlement_date")["settlement_period"].apply(sorted)
    expected = cal.groupby("settlement_date")["periods_in_day"].first()
    bad = [d for d, p in got.items() if d in expected and p != list(range(1, expected[d] + 1))]
    # Short days are kept (a few missing periods are gaps, not misalignment); duplicated or
    # out-of-range periods mean the day can't be trusted.
    bad = [d for d in bad if len(set(got[d])) != len(got[d]) or max(got[d]) > expected[d]]
    return df[~df["settlement_date"].isin(bad) & df["settlement_date"].isin(expected.index)], bad


def build(end: str | None = None) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    """The table up to `end`: yesterday by default, tomorrow for the live forecast."""
    end = end or (dt.date.fromisoformat(TODAY) - dt.timedelta(days=1)).isoformat()
    cal = settlement_calendar(START, end)
    table, dropped = cal, {}
    sources = {
        "neso_historic": neso.load_historic(),
        "neso_performance": neso.load_performance(),
        "elexon_system_prices": elexon.load_system_prices(),
        "elexon_market_index": elexon.load_market_index(),
        "elexon_recent_demand": elexon.load_recent_demand(),
        "elexon_neso_forecast": elexon.load_neso_forecast(),
    }
    for name, df in sources.items():
        df, dropped[name] = clean_days(df, cal)
        table = table.merge(df, on=KEY, how="left")
    table["demand_outturn"] = table["demand_outturn"].fillna(table.pop("live_demand"))
    w = weather.load().resample("30min").interpolate(limit=1, limit_area="inside")
    table = table.merge(w, left_on="start_utc", right_index=True, how="left")
    table = table.merge(day_flags(table["settlement_date"]), on="settlement_date", how="left")
    return table, dropped


def report(table: pd.DataFrame, dropped: dict[str, list[str]]) -> str:
    dup = int(table.duplicated(KEY).sum())
    odd = table.groupby("settlement_date")["periods_in_day"].first().value_counts().sort_index()
    lines = [
        "# Data report", "",
        f"Built {TODAY} by `wattif-build`. One row per settlement date and period.", "",
        f"- Rows: {len(table):,}",
        f"- Dates: {table.settlement_date.min()} to {table.settlement_date.max()}",
        f"- Duplicate keys: {dup}",
        "- Days by periods in day: " + ", ".join(f"{n} periods: {c:,}" for n, c in odd.items()),
        "", "## Coverage and gaps", "",
        "Missing counts only inside each column's own first-to-last range.", "",
        "| Column | First | Last | Rows | Missing | Days with gaps (first 5) |",
        "|---|---|---|---|---|---|",
    ]
    skip = set(KEY) | {"start_utc", "periods_in_day", "day_of_week"} | {c for c in table if c.startswith("is_")}
    for c in [c for c in table.columns if c not in skip]:
        have = table.loc[table[c].notna(), "settlement_date"]
        if have.empty:
            lines.append(f"| {c} | – | – | 0 | – | – |")
            continue
        span = table[table.settlement_date.between(have.min(), have.max())]
        miss = span.loc[span[c].isna(), "settlement_date"].unique()
        lines.append(f"| {c} | {have.min()} | {have.max()} | {len(span):,} | {span[c].isna().sum():,} "
                     f"| {len(miss)}: {', '.join(miss[:5])} |")
    lines += ["", "## Days dropped per source (periods misaligned or duplicated)", ""]
    lines += [f"- {k}: {', '.join(v) if v else 'none'}" for k, v in dropped.items()]
    lines += ["", "Stand-ins: `mid_price` is the APX Market Index, not the day-ahead auction price. "
              "Weather `*_d1`/`*_d2` are forecasts issued 1 and 2 days ahead; the others are ERA5 actuals.", ""]
    return "\n".join(lines)


def main() -> None:
    table, dropped = build()
    assert not table.duplicated(KEY).any(), "duplicate keys"
    assert set(table["periods_in_day"]) <= {46, 48, 50}, "unexpected day length"
    out = DATA / "processed"
    out.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out / "halfhourly.parquet", index=False)
    REPORT.write_text(report(table, dropped))
    print(f"wrote {out / 'halfhourly.parquet'} ({len(table):,} rows) and {REPORT}")


if __name__ == "__main__":
    main()
