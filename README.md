# WattIf

A day-ahead decision tool for a GB electricity supplier: forecast tomorrow's half-hourly demand as a range, simulate 1,000 possible tomorrows of demand and imbalance prices, and recommend how many MWh to buy for each half-hour. Each recommendation, the action taken and its outcome go into an append-only log. Planned: a plain-words explanation of each result, and a nightly drift check.

Status: live recommendation and a first dashboard work, on this machine only (phase 8 of 10). See [docs/decision-brief.md](docs/decision-brief.md) for the product brief, [docs/data-report.md](docs/data-report.md) for what the data covers, [docs/findings.md](docs/findings.md) for the results, [docs/evidence.md](docs/evidence.md) for how it compares with NESO and simple methods, [docs/blend.md](docs/blend.md) for how NESO's forecast is mixed in, and [docs/decision-log.md](docs/decision-log.md) for the log.

## Run

Needs [uv](https://docs.astral.sh/uv/). From the repo root:

```bash
uv sync
uv run wattif-pull    # raw files into data/raw/, stamped with the pull date
uv run wattif-build   # data/processed/halfhourly.parquet and docs/data-report.md
uv run wattif-backtest   # forecasts for every past day, about 30 minutes
uv run wattif-simulate   # 1,000 tomorrows: coverage check and fan charts
uv run wattif-decide     # purchases and cost in pounds
uv run wattif-blend      # the same days with NESO's 09:00 forecast mixed in
uv run wattif-evidence   # forecast error and cost with uncertainty, against NESO and simple methods
uv run wattif-log        # replay the backtest through data/ledger.db
uv run wattif-tomorrow   # tomorrow's recommendation, logged; start between 08:00 and 08:50 UK, it waits for NESO's 08:45 forecast
uv run streamlit run app/streamlit_app.py   # dashboard: Decide, Overview and Track record pages
uv run pytest
```

## Data

- NESO Historic Demand Data and Day Ahead Half Hourly Demand Forecast Performance (NESO Open Data Licence)
- Elexon Insights API: system prices, Market Index Data and live demand
- Open-Meteo weather: ERA5 archive and Previous Runs forecasts (CC BY 4.0, non-commercial free tier)

National demand stands in for one supplier's customers, scaled by an assumed market share. The Market Index price stands in for the day-ahead auction price.
