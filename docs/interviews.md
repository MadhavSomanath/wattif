# User research (phase 0.5)

Goal: pin down how the desk makes the day-ahead decision, so the model, the baselines and the decision log match real work. Each assumption below is set from public sources and the data, and is to be confirmed in interviews with people who do this work.

## Working assumptions

| # | Assumption | Basis | Status |
|---|---|---|---|
| A1 | The purchase is decided by **09:00 on D-1**, before the EPEX 60-minute auction closes at 09:20 | Auction times (EPEX 09:20, N2EX 09:50, EPEX half-hourly 15:30). A fixed cut-off keeps every model input clearly available at decision time. | Set; to confirm |
| A2 | The desk starts from **NESO's day-ahead forecast and adjusts by judgement** | NESO's forecast is public and in the data from Apr 2021, so the main baseline is measured on real numbers. It is public on Elexon by 08:45, before the decision, so it is both an input and the benchmark (corrected 12 Dec 2026). | Set; to confirm |
| A3 | Purchases are set per **half-hour** | Matches settlement, imbalance prices and every data source. | Set; to confirm |
| A4 | Each half-hour shows **one recommended MWh plus the P10–P90 range** and the cost if wrong | Uses the full simulation and can be checked against outcomes (interval coverage). | Set; to confirm |
| A5 | The cost of a wrong forecast is the **imbalance price** on the gap | System prices are complete from Nov 2015. Intraday trading also closes gaps in practice, but has no free price history, so it is out of scope. | Set; to confirm |
| A6 | The portfolio is **5% of national demand** | Matches the brief. Decisions do not depend on the share; £ results scale with it and are also shown per 1%. | Set; to confirm |
| A7 | The analyst overrides for **known events, a forecast that looks off, a portfolio change, or price-spike risk** | These four become the `override_reason` values in the decision log (phase 7). | Set; to confirm |

## Script (15–20 minutes)

1. Walk me through yesterday morning on the desk. What did you look at first?
2. What forecast do you start from? How much do you trust it?
3. When did a forecast last cost you money? What happened?
4. Do you think in half-hours, blocks or the whole day?
5. What would make you override a model's number?
6. What would you need to see to trust an automated recommendation?
7. How do you know a forecast has started to drift?

## Interview notes

None held yet. For each one, record role and company type (no names), date, answers to 1–7, one quote worth keeping, and which assumptions it confirms or changes.

## Summary

_After 3 or more interviews: what changed in the assumptions, and why._
