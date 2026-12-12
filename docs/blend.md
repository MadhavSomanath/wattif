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
