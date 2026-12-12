# Does WattIf plus NESO beat NESO alone?

**Correction, 12 Dec 2026:** NESO's forecast is public by 08:45, not 09:33, so this also applies to the 09:00 decision. See [blend.md](blend.md) for the version in use.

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

## Result

2024-06-01 to 2026-12-10, 923 days. Made by `uv run python -m wattif.neso_test`.

| Method | Average error | Average miss (MW) | 2024 | 2025 | 2026 | Cost per year |
|---|---|---|---|---|---|---|
| NESO alone | 2.75% | 687 | 2.36% | 2.69% | 3.06% | £0.87m |
| WattIf alone | 4.06% | 1,017 | 3.99% | 4.05% | 4.12% | £1.15m |
| Blend | 2.62% | 653 | 2.29% | 2.56% | 2.89% | £0.91m |
| Correction | 2.79% | 700 | 2.44% | 2.71% | 3.10% | £0.95m |

| Candidate | Error saved against NESO (points) | 97.5% range | Closer than NESO | Passes |
|---|---|---|---|---|
| Blend | +0.13 | +0.10 to +0.17 | 66% of days | Yes |
| Correction | -0.04 | -0.09 to +0.01 | 48% of days | No |

WattIf's share in the blend ran from 15% to 22%. Costs use a 5% market share and the Market Index price in place of the day-ahead price, and mix forecast quality with luck on prices.
