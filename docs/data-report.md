# Data report

Built 2026-12-11 by `wattif-build`. One row per settlement date and period.

- Rows: 314,544
- Dates: 2009-01-01 to 2026-12-10
- Duplicate keys: 0
- Days by periods in day: 46 periods: 18, 48 periods: 6,517, 50 periods: 18

## Coverage and gaps

Missing counts only inside each column's own first-to-last range.

| Column | First | Last | Rows | Missing | Days with gaps (first 5) |
|---|---|---|---|---|---|
| nd | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| tsd | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| embedded_wind_mw | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| embedded_wind_capacity_mw | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| embedded_solar_mw | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| embedded_solar_capacity_mw | 2009-01-01 | 2026-11-20 | 313,584 | 0 | 0:  |
| demand_outturn | 2021-04-01 | 2026-12-10 | 99,842 | 100 | 2: 2021-10-31, 2022-10-30 |
| neso_forecast | 2021-04-01 | 2026-12-10 | 99,842 | 100 | 2: 2021-10-31, 2022-10-30 |
| triad_estimate | 2021-04-01 | 2026-12-10 | 99,842 | 100 | 2: 2021-10-31, 2022-10-30 |
| system_price | 2015-11-06 | 2026-12-10 | 194,544 | 67 | 15: 2015-11-06, 2016-01-03, 2018-10-18, 2018-12-12, 2019-01-01 |
| niv_mwh | 2015-11-06 | 2026-12-10 | 194,544 | 67 | 15: 2015-11-06, 2016-01-03, 2018-10-18, 2018-12-12, 2019-01-01 |
| mid_price | 2016-09-12 | 2026-12-10 | 179,618 | 3,027 | 243: 2016-09-12, 2016-09-16, 2016-09-21, 2016-09-25, 2016-09-26 |
| mid_volume_mwh | 2016-09-12 | 2026-12-10 | 179,618 | 3,027 | 243: 2016-09-12, 2016-09-16, 2016-09-21, 2016-09-25, 2016-09-26 |
| temp_c | 2009-01-01 | 2026-12-05 | 314,304 | 1 | 1: 2026-12-05 |
| solar_wm2 | 2009-01-01 | 2026-12-05 | 314,304 | 1 | 1: 2026-12-05 |
| cloud_cover | 2009-01-01 | 2026-12-05 | 314,304 | 1 | 1: 2026-12-05 |
| wind_kmh | 2009-01-01 | 2026-12-05 | 314,304 | 1 | 1: 2026-12-05 |
| temp_c_d1 | 2024-02-04 | 2026-12-10 | 49,968 | 1 | 1: 2026-12-10 |
| temp_c_d2 | 2024-02-05 | 2026-12-10 | 49,920 | 1 | 1: 2026-12-10 |
| solar_wm2_d1 | 2024-03-06 | 2026-12-10 | 48,480 | 35 | 2: 2024-03-06, 2026-12-10 |
| solar_wm2_d2 | 2024-03-07 | 2026-12-10 | 48,432 | 35 | 2: 2024-03-07, 2026-12-10 |
| cloud_cover_d1 | 2024-02-04 | 2026-12-10 | 49,968 | 1 | 1: 2026-12-10 |
| cloud_cover_d2 | 2024-02-05 | 2026-12-10 | 49,920 | 1 | 1: 2026-12-10 |
| wind_kmh_d1 | 2024-02-04 | 2026-12-10 | 49,968 | 1 | 1: 2026-12-10 |
| wind_kmh_d2 | 2024-02-05 | 2026-12-10 | 49,920 | 1 | 1: 2026-12-10 |

## Days dropped per source (periods misaligned or duplicated)

- neso_historic: none
- neso_performance: 2021-10-31, 2022-10-30
- elexon_system_prices: none
- elexon_market_index: none

Stand-ins: `mid_price` is the APX Market Index, not the day-ahead auction price. Weather `*_d1`/`*_d2` are forecasts issued 1 and 2 days ahead; the others are ERA5 actuals.
