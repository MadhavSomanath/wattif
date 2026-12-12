# Findings (phase 2)

Six charts of the half-hourly table, made by `uv run python -m wattif.see`. Charts 1–4 use 2023–2025, three full years after the 2022 price shock. Clock-change days are left out. Demand is NESO national demand (ND), which excludes embedded solar and wind.

## 1. Daily shape by season

![Daily demand shape by season](figures/1-daily-shape-by-season.png)

Every season peaks around 17:30–18:00. The winter peak averages 38.7 GW against 26.5 GW in summer, so the same half-hour can need almost 50% more energy in January than in July.

## 2. Weekday vs weekend

![Weekday vs weekend demand](figures/2-weekday-vs-weekend.png)

Weekdays average 27.2 GW, Saturdays 24.2 GW, Sundays 23.8 GW and England & Wales bank holidays 23.0 GW. Most of the gap is the 06:00–09:00 morning ramp, and bank holidays look like Sundays.

## 3. Demand vs temperature

![Daily demand vs temperature](figures/3-demand-vs-temperature.png)

On weekdays below about 15 °C, each degree colder adds about 0.8 GW of average demand. Above 15 °C the line is flat (+0.06 GW per degree), so GB shows little air-conditioning load. The relationship bends, which suits tree models.

## 4. Midday demand vs sunshine

![Midday demand vs sunshine](figures/4-midday-demand-vs-solar.png)

On summer weekdays at 12:00–13:00, each extra 100 W/m² of sunshine cuts national demand by about 1.0 GW (correlation −0.65). Rooftop solar hides demand from the grid (pitfall P4), so the solar forecast matters as much as temperature at midday.

## 5. Yearly trend

![Yearly average demand](figures/5-yearly-trend.png)

National demand fell from 35.9 GW (2009) to 26.2 GW (2025), down 27%. Adding embedded solar and wind back, the fall is 36.6 to 30.2 GW, down 17%, so about a third of the drop is demand moving behind the meter. Both lines have been flat since 2023. Tree models cannot extrapolate a trend (P3), so training will weight recent years or model demand relative to its recent level.

## 6. Imbalance spread vs NESO forecast error

![Imbalance spread by NESO forecast error](figures/6-spread-vs-forecast-error.png)

The expected link holds. When demand came in 2 GW above NESO's day-ahead forecast, the median system price was £11.9/MWh above the market index. When it came in 2 GW below, it was £9.4 below. The grid was short in 58% of half-hours where demand beat the forecast by more than 1 GW, against 41% where it fell short by more than 1 GW.

The link is weak, though: correlation 0.05, and the middle 50% of spreads spans about £40–50 in every bin. Most of the price risk comes from things other than demand error, such as wind and plant outages.

Medians sit at exactly £0 near zero error because in about 7% of half-hours the system price equals the market index.

## What this means for the next phases

- **Phase 3 features:** settlement period, day type (weekday, Saturday, Sunday, bank holiday), temperature with a bend at about 15 °C, solar radiation forecast, embedded solar capacity, and a recent demand level instead of a raw year.
- **Phase 4 simulation:** sample the spread conditioned on demand error as planned, but keep wide noise around it. Demand error explains only a small part of the spread.
- **Phase 6 decision:** being short costs a little more than being long (+£11.9 against −£9.4 at 2 GW), so the best purchase may sit slightly above the median forecast. Phase 6 will measure this, not assume it.

Stand-ins: MID is the APX Market Index, not the day-ahead auction price. National demand stands in for a supplier's portfolio.

## Phase 3: how good is the forecast?

Full tables: [backtest.md](backtest.md). Main window 2024-03 to 2026-12, inputs known at 09:00 on D-1.

- WattIf's median is off by 4.1% on average (calibrated), against 7.8% for the 4-week average and 8.1% for last week. It beats both simple baselines by about 45%.
- NESO's forecast is off by 2.8%. It is published after our decision and is built by a team with more inputs, so WattIf does not match it yet.
- Weather forecast error costs little: 4.1% with forecasts against 4.0% with actual weather. The gap to NESO is not the weather.
- Before calibration, the P10–P90 range held only 63% of outcomes against 80% nominal. After shifting each quantile by its last 90 days of misses, it holds 76% (P05–P95: 87% against 90%), inside the ±5-point guardrail. The range is about 3.2 GW wide.
- Adding wind speed, embedded wind capacity and the morning of D-1 (to 08:00) cut the error from 4.6% to 4.2% and narrowed the range from 3.6 to 3.2 GW. The first version had none of these. Solar and Christmas inputs (12 Dec 2026, below) took it to 4.1%.
- Wind is a city-population average; embedded wind farms sit mostly in rural Scotland and the north, so wind-farm sites may help further.

## Phase 4: 1,000 tomorrows

Details: [simulation.md](simulation.md). The simulated ranges match reality: 77.4% of half-hours fall inside the middle 80% and 87.7% inside the middle 90%, the same as the backtest quantiles. The whole-day average lands inside its middle 80% on 78.3% of days, so the link between half-hours is about right. Mean spread is £0.3/MWh simulated and £0.4/MWh actual.

## Phase 5: owner tests

`tests/test_owner.py` trains on 2021–2024 and checks 2025 against what a grid analyst expects. All pass:

- Demand is never negative, even with extreme heat and sun.
- Saturdays and Sundays are at least 5% below every weekday.
- Marking a weekday as a bank holiday lowers it by more than 2%.
- Christmas Day is below every ordinary December day.
- 5 °C colder winter days raise demand by more than 2%.
- 300 W/m² more summer midday sun lowers demand by more than 3%.
- Clock-change days get 46 and 50 half-hours.
- No future leakage (P11), in `tests/test_model.py`.

Broken-input check: with temperature fed in with its sign flipped, `test_cold_days_higher` fails; restored, all pass.

Weak spot: Christmas Day is forecast too high. The 2021–2024 model put 25 Dec 2025 6% above what happened; the backtest's monthly retrained model was 1.5% high.

## Phase 6: how much to buy

Details: [decision.md](decision.md). At 5% share, Mar 2024 – Dec 2026, cost against perfect foresight (MID stands in for the day-ahead price):

- WattIf's P75 rule costs £0.97m a year, against £3.24m for the 4-week average, £3.40m for last week and £1.13m for buying WattIf's middle forecast. NESO's forecast, published after the decision, costs £0.89m.
- Lowest expected cost always buys at an edge of the range, because single pricing makes cost a straight line in the purchase. It cost £1.43m a year, so the P75 rule is the main rule (decided 11 Dec 2026).
- One day, 8 Jan 2025 (imbalance price £2,900/MWh in the evening), is 31% of WattIf's total cost. Without it WattIf costs £0.67m a year against NESO's £0.79m.
- Guardrail not met: WattIf's worst-5% day costs £21.4k against NESO's £18.1k.
- Scaling all spreads leaves every decision unchanged; making being short 50% costlier moves the purchase up by about 160 MW nationally (to 265 MW above the middle forecast) and widens the saving over the middle forecast to £0.86m a year.

## Sanity check and fixes (12 Dec 2026)

- Cost against perfect foresight is a net figure: WattIf gains in about 45% of half-hours, so the exact pounds are not solid. **Corrected later the same day:** this line also said the ranking of rules was solid. It is not for WattIf against NESO (see "Independent review" below).
- A few days drive the total. 8 Jan 2025 is the largest: WattIf missed by 3.2 GW while imbalance prices reached about £2,000/MWh; NESO missed by 0.6 GW. The spread model has no view of grid tightness, so spikes are not foreseen.
- Midday misses tracked the change in sunshine since last week (correlation −0.34, about 400 MW per 100 W/m²): lag_7d carried last week's sunshine and the model could not net it out. Added estimated solar output (sunshine × capacity) and its change since last week; the leftover fell to about 125 MW per 100 W/m². Midday error is still 5.9% against NESO's 4.3%.
- After that change the Christmas owner test failed by 30 MW. One flag covered 24 Dec–2 Jan; added a day counter (0 on 24 Dec … 9 on 2 Jan). Christmas Day is still forecast 2–6% high.

| | Before | After |
|---|---|---|
| Error (MAPE) | 4.2% | 4.1% |
| WattIf P75 cost, per year at 5% | £1.23m | £1.05m |
| Without 8 Jan 2025: WattIf vs NESO | £0.81m vs £0.79m | £0.60m vs £0.79m |
| Worst-5% day: WattIf vs NESO | £22.7k vs £18.1k | £20.2k vs £18.1k |

The "After" column is the state before the holiday fix below.

## 8 January 2025 and the holiday fix (12 Dec 2026)

Why the costliest day was missed by 3.8 GW on average:

- "Same day last week" was New Year's Day, about 12 GW lower on average, and the 4-week average included Christmas. Swapping in ordinary December Wednesdays halved the miss in a one-off test.
- The weather forecast was not the cause: with actual weather the miss was about the same.
- It recurs: on the 29 ordinary days that fall a week after a holiday, the forecast was 897 MW too low on average (37 MW on other ordinary days).

Fix: the model's look-backs (same day last week, 4-week average, D-1 morning comparison, change in sunshine) now skip bank holidays and 24 Dec–2 Jan and use the last ordinary same weekday. The "Last week" and "4-week average" baselines stay plain look-backs.

| | Before | After |
|---|---|---|
| 8 Jan 2025: average miss | 3.8 GW | 2.1 GW |
| 8 Jan 2025: cost at 5% | £1.26m | £0.83m |
| Error, week after a holiday (29 days) | 4.3% | 3.6% |
| Error, all days | 4.1% | 4.1% |
| WattIf P75 cost, per year at 5% | £1.05m | £0.97m |
| Without 8 Jan 2025: WattIf vs NESO | £0.60m vs £0.79m | £0.67m vs £0.79m |
| P75 rule's saving over the middle forecast, per year | £0.31m | £0.16m |
| Worst-5% day: WattIf vs NESO | £20.2k vs £18.1k | £21.4k vs £18.1k |

- The whole saving comes from 8 Jan 2025. On all other days the fix costs about £0.07m a year more, within chance (90% range from resampling weeks: £0.16m worse to £0.01m better). It was kept because the old comparison was wrong, and because the error falls across the post-holiday days.
- The fault was found on this same data, so the gain on 8 Jan is not an independent test.
- Also tried: leaving holidays out of the 28-day level. It cut the 8 Jan miss only to 1.9 GW and cost £1.02m a year, so it was not adopted.
- About 2 GW of the 8 Jan miss is still unexplained.

## Phase 7: decision log

Details: [decision-log.md](decision-log.md). All 48,720 backtest half-hours were replayed through an append-only log.

- 1,006 of 1,015 days have every field. The other 9 miss 24 half-hours in total, where a source price, demand or NESO figure is missing.
- The log's costs match Phase 6 on every shared half-hour (48,684). Its total, £2.70m against £2.69m, includes 12 half-hours Phase 6 leaves out because a baseline is missing.
- Override rate is 0% because the replay accepts every recommendation. A real rate needs real analysts.

## Phase 8, part 1: live recommendation

`uv run wattif-tomorrow` pulls the latest data, forecasts tomorrow and writes the recommendation to the decision log.

- With everything unknown at 09:00 on D-1 blanked out, it gives exactly the backtest's ranges and purchases for 9 Dec 2026.
- NESO's demand file is updated once a day, at 09:15 on 11 Dec 2026, so it cannot supply that morning's demand by 09:00. Elexon publishes the same figures as each half-hour ends. They match NESO's on all 51,600 half-hours from Jan 2024 to 10 Dec 2026, and every figure the model uses was out by 09:00. The backtest therefore stands; the live run reads Elexon.
- It refuses to recommend if this morning's demand, yesterday's demand or tomorrow's weather forecast is incomplete, or if the backtest is too old to calibrate from.

## Phase 8, part 2: dashboard, first version

`app/streamlit_app.py` is one dark page, read top to bottom: the amount to buy, how the day could go, your decision (accept or change a block), how WattIf has done, and any past day compared with NESO, last week and the 4-week average. A "What if" panel changes the weather forecast and re-runs the model, the 1,000 days and the purchase.

What-if checks, change in forecast demand:

| | 9 Dec 2026 | 8 Jul 2026 |
|---|---|---|
| 5 °C colder | +7.1% | −5.4% |
| 5 °C warmer | −1.0% | +4.5% |
| Sunshine 50% lower / higher | +0.7% / −0.6% | +6.7% / −2.2% |
| Wind 50% lower / higher | +4.1% / −3.7% | +0.3% / −1.2% |

- Sliders stop at ±5 °C and ±50%: beyond that the answers flatten or wobble, because the model has seen few such days.
- Only demand reacts. Prices are drawn from the last year whatever the weather, so a what-if understates how a cold, still day would raise prices.

- The first version showed "WattIf beat NESO on 52% of days", counted in pounds. It was replaced by forecast error, where NESO is closer on 77% of days (see "Independent review" below).
- Left out for now: Explain button, stress-test replays, sensitivity table, full log view.

## Independent review (12 Dec 2026)

A reviewer with no part in the build challenged the logic. Its main numbers were recomputed and held. Details: [evidence.md](evidence.md).

- **Pounds cannot lead.** Adding a flat 1,000 MW to NESO's forecast makes it miss by 66% more, yet cuts its cost from £0.89m to £0.71m a year. Cost mixes forecast quality with luck on prices.
- **NESO forecasts better:** 2.8% average error against WattIf's 4.1%. In pounds the two cannot be separated: between £0.60m worse and £0.32m better a year, and the sign flips without 8 Jan 2025.
- **WattIf beats the simple methods,** also when they skip holidays as it does, and also without 8 Jan 2025. Fair versions cost £2.70m (4-week average) and £2.74m (last week) a year, not £3.24m and £3.40m.
- **The P75 rule is a small, unproven tilt.** It saves £0.16m a year over buying the middle forecast (£0.02m to £0.33m), and its worst days cost slightly more, not less.
- **"NESO comes too late" only holds for a 09:00 decision.** NESO publishes at about 09:33; other auctions close at 09:50 and 15:30. Next question: does WattIf with NESO's forecast as an input beat NESO alone?
- **What-if ranges are rough.** For 9 Dec 2026, a cold snap raises demand but narrows the likely range from 3.1 to 2.6 GW, when an unusual day should be less certain.
- **The model was tuned on this period.** Live days, from 13 Dec 2026, are the only clean test.

## Dashboard, second version: three pages (12 Dec 2026)

The single page is now three, one per reader. This replaces the layout described under "Phase 8, part 2".

- **Overview** (leader, opens first): decided or awaiting decision, the amount, the likely range, the change on last week, recent error for WattIf and NESO, and the cost of a bad day. Decisions are listed once there are any.
- **Decide** (analyst): the same amount with the 1,000 days, the decision, the least sure hours, and a weather test that is labelled "Test only". All half-hours download as CSV.
- **Track record** (anyone checking): error and cost against NESO and simple methods, and any past day.
- Reworked after two AI reviews, one playing a head of trading and one an analyst. These are not user research.
- The reader roles are assumptions. No analyst or leader has tried it yet.

## WattIf plus NESO against NESO alone (12 Dec 2026)

Plan, pass mark (set before the run) and full table: [neso-test.md](neso-test.md). 1 Jun 2024 to 10 Dec 2026, 923 days.

- **The blend passed.** About 80% NESO and 20% WattIf cuts average error from 2.75% to 2.62%, about 5% less error (97.5% range of the gain: 0.10 to 0.17 points). It was better in all three years, 27 of 31 months and 66% of days.
- **The correction model failed** (2.79%). Learning NESO's habits without same-day weather does not help.
- **WattIf's forecast is what helps.** Blending the 4-week average or last week into NESO the same way gains only 0.01 points.
- **Bad days improve too:** the worst-5% day's error falls from 5.1% to 4.7%. This was checked after the run, not part of the pass mark.
- **No proven saving in pounds.** The blend cost £0.04m a year more than NESO, with a range from £0.15m more to £0.04m less; without 8 Jan 2025 it is level.
- **Limits:** it needs a decision after about 09:33, so it cannot be used for the 09:00 decision. WattIf's inputs were tuned on this period, so live days are still the clean test. The range and buying rule have not been rebuilt around the blend.

## Correction: NESO's forecast is public before 09:00 (12 Dec 2026)

Earlier sections, backtest.md, decision.md and neso-test.md say NESO publishes at about 09:33, after the 09:00 decision. **That is wrong.** The 09:33 came from the time stamp in NESO's own file.

- Elexon publishes the same forecast (dataset NDF) at 08:45 UK. Seen live on 12 Dec at 09:08, stamped 08:45, and on all 60 past days sampled, summer and winter.
- By 09:00 it covered every half-hour on 1,013 of 1,015 days (gaps on 24 Aug 2024 and 15 Jul 2025, so a fallback is needed). From 05:00 onwards it was identical to NESO's final version on 91% of days; 00:00 to 05:00 is usually updated at 09:16.
- So NESO's forecast can be an input to the 09:00 decision, and "WattIf is earlier" is not a reason to use WattIf.

The blend test was repeated with only what was visible by 09:00 (latest stamp used: 08:54), 923 days. This second run was not planned in advance; it uses the same method and pass mark.

| Method | Average error |
|---|---|
| NESO as shown by 09:00 | 2.84% |
| NESO, final version | 2.75% |
| WattIf alone | 4.06% |
| **Blend, at 09:00** | **2.69%** |

The blend saves 0.15 points (97.5% range 0.11 to 0.20), in all three years, and passes the same mark.

Not yet checked: whether Elexon's 08:45 stamp is also the minute the figures can be downloaded.

## The recommendation now uses the blend (12 Dec 2026)

- `wattif-tomorrow` waits for NESO's 08:45 forecast, mixes it with WattIf's and logs one recommendation. If NESO's is not complete by 08:55 it uses WattIf alone and says so. Plan and result: [blend.md](blend.md).
- The log marks which one was used: model versions ending in `-blend` include NESO's forecast. The recommendation for 13 Dec 2026 was logged before this change and is WattIf alone.
- Weather tests move the blend by WattIf's full change, because NESO's forecast cannot react to a weather change that is only imagined.
