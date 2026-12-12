# Decision brief

Status: **Approved by the user, 11 Dec 2026.** Facts are from the live checks in WattIf.md §14.1. Items marked _interviews_ are confirmed or changed in Phase 0.5.

## Problem
A GB supplier buys most of tomorrow's electricity the day before. Any gap between what it bought and what its customers used is settled at the single imbalance price. When the grid is short, that price averaged about £32/MWh above the market index; when long, about £30 below (Apr 2021 to Dec 2026). Short positions tend to land on tight, expensive days, so a wrong guess costs more than its size suggests.

## User and job
Short-term trading and forecasting analyst at a mid-sized GB supplier. Each morning they set tomorrow's purchase for 48 half-hours.
- **Today they:** buy close to a vendor or NESO forecast, adjusted by judgement. _interviews_
- **They want:** one recommended number per half-hour, the range behind it, what it costs if wrong, and a reason they can repeat to their manager.

## Decision
MWh to buy for each half-hour of D+1, decided by **09:00 UK time on D-1**, ahead of the EPEX day-ahead auction (closes 09:20). _interviews_
- The model uses only data published before 09:00.
- NESO's day-ahead forecast, as shown on Elexon by 09:00, is mixed into the recommendation. **Changed 12 Dec 2026:** it was left out at first because it was wrongly thought to come out at 09:33.

## Success metric
£ saved per year against "buy NESO's day-ahead forecast", over the backtest, at 5% market share. Also shown per 1% share, since £ scales in proportion to share.

**Revised 12 Dec 2026:** forecast error and range coverage now lead; £ comes second and always with its uncertainty. £ against perfect foresight also rewards luck with prices, so on its own it can favour a worse forecast (evidence.md).

## Baselines
1. Same half-hour last week.
2. Average of the same half-hour over the last 4 weeks.
3. NESO's day-ahead forecast. This one is published after our decision time, so it has more information than WattIf. It is the bar to match, labelled as such.

## Guardrails
- P95 daily cost no worse than the NESO-forecast baseline.
- Forecast interval coverage within ±5 points of nominal.
- Override rate tracked once the decision log runs.

## Backtest window
- **Main result:** Mar 2024 to Nov 2026, the period with true day-before weather forecasts.
- **Longer run:** Apr 2021 onward, labelled "with near-perfect weather".
- **Stress test:** the 2021–22 price crisis, reported on its own, not inside the main average.

## Non-goals
Intraday trading, long-term hedging, battery dispatch, multiple suppliers, any real trading connection.

## Assumptions
- **Portfolio:** 5% × NESO national demand. Real portfolios are noisier; the result is a best case on that front.
- **Price:** the Elexon Market Index (APX) stands in for the day-ahead auction price. Labelled a stand-in everywhere.
- **Imbalance price:** single price throughout (verified for every period since Nov 2015).
- **Granularity:** purchases are half-hourly. The 09:20 auction trades hourly blocks; the 15:30 half-hourly auction and intraday trading reshape them.
- **Target:** NESO `Demand_Outturn` (matches national demand within about 0.1%).

## Risks
- **Weather honesty:** day-before forecasts exist only from Mar 2024, which limits the main backtest to about 2.7 years.
- **Stand-in price:** results in £ depend on MID behaving like the auction price.
- **Data quirks:** mislabelled NESO timestamps, a broken clock-change day (2022-10-30), 10 missing price half-hours.
- **TRIAD:** peak suppression in winters 2021–22 to 2024–25, zero since.
- Full list: WattIf.md §7 (pitfalls P1 to P15).

## Rollout
Shadow (watch only) → suggest (analyst approves or overrides) → decide (automatic within limits). Entry and exit criteria per stage are written in Phase 10.

## Open questions for interviews (Phase 0.5)
- Is 09:00 on D-1 the real decision time, and which auction do they use?
- How close to a vendor or NESO forecast do they buy today?
- What does a bad day cost them, and who notices?
- Would they trust a range more than a single number?
