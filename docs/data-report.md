# Data report

Built 2026-12-12 by `wattif-build`. One row per settlement date and period.

- Rows: 314,592
- Dates: 2009-01-01 to 2026-12-11
- Duplicate keys: 0
- Days by periods in day: 46 periods: 18, 48 periods: 6,518, 50 periods: 18

## Coverage and gaps

Missing counts only inside each column's own first-to-last range.

| Column | First | Last | Rows | Missing | Days with gaps (first 5) |
|---|---|---|---|---|---|
| nd | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| tsd | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| embedded_wind_mw | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| embedded_wind_capacity_mw | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| embedded_solar_mw | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| embedded_solar_capacity_mw | 2009-01-01 | 2026-11-21 | 313,632 | 0 | 0:  |
| demand_outturn | 2021-04-01 | 2026-12-11 | 99,890 | 100 | 2: 2021-10-31, 2022-10-30 |
| neso_forecast | 2021-04-01 | 2026-12-11 | 99,890 | 100 | 2: 2021-10-31, 2022-10-30 |
| triad_estimate | 2021-04-01 | 2026-12-11 | 99,890 | 100 | 2: 2021-10-31, 2022-10-30 |
| system_price | 2015-11-06 | 2026-12-11 | 194,592 | 67 | 15: 2015-11-06, 2016-01-03, 2018-10-18, 2018-12-12, 2019-01-01 |
| niv_mwh | 2015-11-06 | 2026-12-11 | 194,592 | 67 | 15: 2015-11-06, 2016-01-03, 2018-10-18, 2018-12-12, 2019-01-01 |
| mid_price | 2016-09-12 | 2026-12-11 | 179,666 | 3,027 | 243: 2016-09-12, 2016-09-16, 2016-09-21, 2016-09-25, 2016-09-26 |
| mid_volume_mwh | 2016-09-12 | 2026-12-11 | 179,666 | 3,027 | 243: 2016-09-12, 2016-09-16, 2016-09-21, 2016-09-25, 2016-09-26 |
| neso_0900 | 2024-03-01 | 2026-12-10 | 48,720 | 48 | 2: 2024-08-24, 2025-07-15 |
| temp_c | 2009-01-01 | 2026-12-06 | 314,352 | 1 | 1: 2026-12-06 |
| solar_wm2 | 2009-01-01 | 2026-12-06 | 314,352 | 1 | 1: 2026-12-06 |
| cloud_cover | 2009-01-01 | 2026-12-06 | 314,352 | 1 | 1: 2026-12-06 |
| wind_kmh | 2009-01-01 | 2026-12-06 | 314,352 | 1 | 1: 2026-12-06 |
| temp_c_d1 | 2024-02-04 | 2026-12-11 | 50,016 | 0 | 0:  |
| temp_c_d2 | 2024-02-05 | 2026-12-11 | 49,968 | 0 | 0:  |
| solar_wm2_d1 | 2024-03-06 | 2026-12-11 | 48,528 | 34 | 1: 2024-03-06 |
| solar_wm2_d2 | 2024-03-07 | 2026-12-11 | 48,480 | 34 | 1: 2024-03-07 |
| cloud_cover_d1 | 2024-02-04 | 2026-12-11 | 50,016 | 0 | 0:  |
| cloud_cover_d2 | 2024-02-05 | 2026-12-11 | 49,968 | 0 | 0:  |
| wind_kmh_d1 | 2024-02-04 | 2026-12-11 | 50,016 | 0 | 0:  |
| wind_kmh_d2 | 2024-02-05 | 2026-12-11 | 49,968 | 0 | 0:  |

## Days dropped per source (periods misaligned or duplicated)

- neso_historic: none
- neso_performance: 2021-10-31, 2022-10-30
- elexon_system_prices: none
- elexon_market_index: none
- elexon_recent_demand: none
- elexon_neso_forecast: none

Stand-ins: `mid_price` is the APX Market Index, not the day-ahead auction price. Weather `*_d1`/`*_d2` are forecasts issued 1 and 2 days ahead; the others are ERA5 actuals.
