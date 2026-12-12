# The blended recommendation

## Plan (written and committed before the first run, 12 Dec 2026)

One recommendation at about 08:50 UK on D-1. It mixes WattIf's middle forecast with NESO's, as NESO's is shown on Elexon by 09:00.

- **Mix:** one share for WattIf, reset each month to the one with the lowest average error on earlier days.
- **Range:** WattIf's own range moved onto the blended middle, then corrected from the blend's misses over the last 90 days.
- **Buying amount:** the same rule as before (lowest 75th-percentile cost over 1,000 imagined days), using the blend's own misses.
- **If NESO's forecast is missing:** WattIf alone, labelled as such.

**Test days:** 1 Sep 2024 to 10 Dec 2026, after three months for the mix (Mar to May 2024) and three for the range (Jun to Aug 2024). Days without NESO's forecast count, using the fallback.

**It replaces WattIf alone only if all of these hold:**

- Average error is lower than NESO's 09:00 forecast, and the 95% range of the gain excludes zero.
- The P10 to P90 range holds 75% to 85% of half-hours, and P5 to P95 holds 86% to 94%.

**Buying rule:** keep the 75th-percentile rule unless it costs clearly more than buying the blend's middle (95% range excludes zero). In that case, buy the middle.

## Result

831 days, one of them on the fallback (15 Jul 2025). Made by `uv run wattif-blend`. **It passes, and replaces WattIf alone.**

| | Blend | NESO by 09:00 | WattIf alone |
|---|---|---|---|
| Average error | **2.73%** | 2.87% | 4.08% |
| 2024 (from Sep) | 2.25% | 2.28% | 4.09% |
| 2025 | 2.70% | 2.83% | 4.05% |
| 2026 | 2.94% | 3.12% | 4.12% |
| P10 to P90 range holds | 78.0% | | 77.0% |
| P5 to P95 range holds | 88.6% | | 87.9% |
| P10 to P90 width | 2,482 MW | | 3,178 MW |
| Cost per year | £0.75m | £0.82m | £0.93m |
| Cost of a day only 1 in 20 exceed | £17.3k | £17.7k | £22.1k |

- **Error saved against NESO:** 0.13 points (95% range 0.09 to 0.18).
- **Range:** inside both marks, and 22% narrower than WattIf alone. 2025 was the weakest year (75.8% and 87.3%).
- **Buying rule kept:** it cost £0.11m a year less than buying the middle (95% range £0.01m to £0.22m less).
- **Pounds against NESO are not proven:** £0.07m a year less, from £0.04m more to £0.17m less.
- **Not a clean test:** WattIf's inputs and the choice to blend came from looking at this same period. Live days are the clean test.
- Costs use a 5% market share and the Market Index price in place of the day-ahead price.
