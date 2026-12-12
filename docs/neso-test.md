# Does WattIf plus NESO beat NESO alone?

## Plan (written and committed before the first run, 12 Dec 2026)

**Question:** for a decision made after NESO publishes (about 09:33), is NESO's forecast more accurate with WattIf's help than on its own?

**Test days:** 1 Jun 2024 to 10 Dec 2026, the same half-hours for every method. The first three months of honest WattIf forecasts (Mar to May 2024) are used only to learn from.

**Two candidates, each refitted at the start of every month on earlier days only:**

1. **Blend:** one weight between WattIf's middle forecast and NESO's, the one with the lowest average miss so far.
2. **Correction:** a model that learns where NESO tends to miss, from the calendar, recent demand, and NESO's own recent misses. Trained from Apr 2021. It gets no same-day weather: forecast weather only exists from 2024, and training on actual weather would teach it to fix NESO's misses with weather nobody knew.

**Pass mark.** A candidate passes only if all three hold:

- Its average error is at least 0.1 percentage points below NESO's.
- The 97.5% range of the improvement, from resampling whole weeks, excludes zero. It is 97.5% rather than 95% because there are two candidates.
- It is also better than NESO in each of 2024, 2025 and 2026.

**If neither passes:** WattIf stays an early estimate with a range, and no more work goes into beating NESO. Pounds are reported but do not decide anything.
