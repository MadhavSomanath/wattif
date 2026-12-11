# WattIf

A day-ahead decision tool for a GB electricity supplier: forecast tomorrow's half-hourly demand as a range, simulate 1,000 possible tomorrows of demand and imbalance prices, and recommend how many MWh to buy for each half-hour. It also logs each decision and its outcome, explains the result in plain words, and checks for drift every night.

Status: data exploration (phase 2). See [docs/decision-brief.md](docs/decision-brief.md) for the product brief, [docs/data-report.md](docs/data-report.md) for what the data covers and [docs/findings.md](docs/findings.md) for what it shows.

## Run

Needs [uv](https://docs.astral.sh/uv/). From the repo root:

```bash
uv sync
uv run wattif-pull    # raw files into data/raw/, stamped with the pull date
uv run wattif-build   # data/processed/halfhourly.parquet and docs/data-report.md
uv run pytest
```

## Data

- NESO Historic Demand Data and Day Ahead Half Hourly Demand Forecast Performance (NESO Open Data Licence)
- Elexon Insights API: system prices and Market Index Data
- Open-Meteo weather: ERA5 archive and Previous Runs forecasts (CC BY 4.0, non-commercial free tier)

National demand stands in for one supplier's customers, scaled by an assumed market share. The Market Index price stands in for the day-ahead auction price.
