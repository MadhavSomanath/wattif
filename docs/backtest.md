# Backtest (phase 3)

Rolling origin: each month's model is trained on everything up to the day before that month's first decision, then forecasts the whole month. Target: NESO demand outturn (national demand). Training starts 2016-01-01. Made by `uv run wattif-backtest`.

## Main result: forecast weather, 2024-03-01 to 2026-12-10

Inputs are only what is known at 09:00 on D-1, including 2-day-ahead weather forecasts.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,048.3 | 8.1 |  |  |  |  |
| 4-week average | 1,997.5 | 7.8 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 687.5 | 2.8 |  |  |  |  |
| WattIf raw (P50) | 1,017.9 | 4.1 | 311.6 | 63.3 | 76.6 | 2,394.8 |
| WattIf calibrated (P50) | 1,044.9 | 4.2 | 307.6 | 76.2 | 87.2 | 3,178.6 |

### By year

| Year | NESO MAPE (%) | WattIf calibrated P50 MAPE (%) |
|---|---|---|
| 2024 | 2.5 | 4.1 |
| 2025 | 2.7 | 4.2 |
| 2026 | 3.1 | 4.2 |

## Same window with near-perfect weather

Actual weather as inputs. The gap to the table above is the cost of weather forecast error.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,048.3 | 8.1 |  |  |  |  |
| 4-week average | 1,997.5 | 7.8 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 687.5 | 2.8 |  |  |  |  |
| WattIf raw (P50) | 987.9 | 3.9 | 303.0 | 65.0 | 77.8 | 2,404.0 |
| WattIf calibrated (P50) | 1,011.5 | 4.0 | 300.2 | 77.9 | 88.4 | 3,191.6 |

## Earlier window with near-perfect weather, 2022-01-01 to 2024-02-29

No archived forecasts exist before 2024-03, so this run is optimistic.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,102.3 | 7.9 |  |  |  |  |
| 4-week average | 2,147.8 | 8.0 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 612.6 | 2.3 |  |  |  |  |
| WattIf raw (P50) | 882.7 | 3.4 | 273.6 | 61.9 | 76.5 | 2,040.1 |
| WattIf calibrated (P50) | 899.6 | 3.4 | 268.2 | 76.9 | 87.6 | 2,826.6 |

Notes:
- NESO's forecast is published at about 09:33 on D-1, after the 09:00 decision, so it uses more information than WattIf. It is the bar to match.
- Pinball loss is averaged over the quantiles 0.05, 0.1, 0.25, 0.5, 0.75, 0.9 and 0.95.
- Nominal coverage is 80% for P10–P90 and 90% for P05–P95.
- Calibrated: each quantile is shifted by how it missed over the previous 90 days of out-of-sample predictions (made before the month starts). Phase 4 uses the calibrated quantiles.
