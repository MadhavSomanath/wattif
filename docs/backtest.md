# Backtest (phase 3)

Rolling origin: each month's model is trained on everything up to the day before that month's first decision, then forecasts the whole month. Target: NESO demand outturn (national demand). Training starts 2016-01-01. Made by `uv run wattif-backtest`.

## Main result: forecast weather, 2024-03-01 to 2026-12-10

Inputs are only what is known at 09:00 on D-1, including 2-day-ahead weather forecasts.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,048.3 | 8.1 |  |  |  |  |
| 4-week average | 1,997.5 | 7.8 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 687.5 | 2.8 |  |  |  |  |
| WattIf raw (P50) | 1,007.3 | 4.0 | 305.9 | 63.9 | 77.1 | 2,367.2 |
| WattIf calibrated (P50) | 1,030.7 | 4.1 | 301.7 | 76.7 | 87.8 | 3,131.6 |

### By year

| Year | NESO MAPE (%) | WattIf calibrated P50 MAPE (%) |
|---|---|---|
| 2024 | 2.5 | 4.1 |
| 2025 | 2.7 | 4.1 |
| 2026 | 3.1 | 4.1 |

## Same window with near-perfect weather

Actual weather as inputs. The gap to the table above is the cost of weather forecast error.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,048.3 | 8.1 |  |  |  |  |
| 4-week average | 1,997.5 | 7.8 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 687.5 | 2.8 |  |  |  |  |
| WattIf raw (P50) | 983.2 | 3.9 | 299.4 | 65.1 | 77.9 | 2,361.2 |
| WattIf calibrated (P50) | 1,004.0 | 4.0 | 296.1 | 78.2 | 88.4 | 3,128.9 |

## Earlier window with near-perfect weather, 2022-01-01 to 2024-02-29

No archived forecasts exist before 2024-03, so this run is optimistic.

| Method | MAE (MW) | MAPE (%) | Pinball loss (MW) | P10–P90 coverage (%) | P05–P95 coverage (%) | P10–P90 width (MW) |
|---|---|---|---|---|---|---|
| Last week | 2,102.3 | 7.9 |  |  |  |  |
| 4-week average | 2,147.8 | 8.0 |  |  |  |  |
| NESO day-ahead (published after 09:00) | 612.6 | 2.3 |  |  |  |  |
| WattIf raw (P50) | 880.7 | 3.3 | 270.2 | 61.7 | 76.2 | 2,011.8 |
| WattIf calibrated (P50) | 894.8 | 3.4 | 263.6 | 77.5 | 87.9 | 2,811.2 |

Notes:
- NESO's forecast is published at about 09:33 on D-1, after the 09:00 decision, so it uses more information than WattIf. It is the bar to match.
- Pinball loss is averaged over the quantiles 0.05, 0.1, 0.25, 0.5, 0.75, 0.9 and 0.95.
- Nominal coverage is 80% for P10–P90 and 90% for P05–P95.
- Calibrated: each quantile is shifted by how it missed over the previous 90 days of out-of-sample predictions (made before the month starts). Phase 4 uses the calibrated quantiles.
