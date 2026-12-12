# WattIf

**How much electricity should a supplier buy for tomorrow, and how sure can it be?**

WattIf answers that every morning for Great Britain. It forecasts tomorrow's demand for each half-hour, simulates 1,000 ways the day could go, recommends how much to buy, and records what was decided and how it turned out.

![WattIf dashboard: the day ahead, a cold-snap test, and the recommendation against actual use](docs/figures/wattif.gif)

*9 December 2026, replayed with only the data available that morning.*

## The problem

A supplier buys most of tomorrow's electricity the day before. Any gap between what it bought and what its customers used is settled at a price it doesn't control, and that price can jump on cold, tight days. The analyst has to commit to 48 half-hourly amounts by 09:00, usually from a single forecast with no sense of how wrong it could be.

## Goals

- Give the analyst one clear amount to buy, with an honest range around it.
- Let them test a weather change before they commit.
- Give a leader the decision and its risk in 30 seconds.
- Keep a record of every recommendation, every human change and every outcome, so trust is earned with evidence.

## What it achieves

Tested on 831 past days (September 2024 to December 2026), using only what was public by 09:00 the day before:

| Forecast | Average error |
|---|---|
| **WattIf** | **2.74%** |
| NESO, the national grid operator | 2.87% |
| Average of the last 4 weeks | 7.9% |
| Same day last week | 8.2% |

- **More accurate than the grid operator's own forecast,** in every year tested and on 65% of days.
- **About a third of the error of the simple methods,** and about £2.2m a year cheaper than buying the 4-week average (95% range £0.8m to £4.4m), for a supplier with 5% of national demand.
- **A range that holds up.** The range meant to hold 8 in 10 outcomes held 78%.

Against NESO the cost saving is £0.07m a year, too small to separate from chance so far, so accuracy is the claim. Some inputs were chosen using this same period; live days are now building the independent record. [Full evidence](docs/evidence.md).

## The product

| Page | For | Answers |
|---|---|---|
| **Overview** | Leader | What are we buying, has it been decided, and what could a bad day cost? |
| **Decide** | Analyst | How could the day go, where is it least sure, and what if the weather changes? Accept or change the amount. |
| **Track record** | Anyone checking | How has it done against NESO and the simple methods, on any past day? |

The recommendation is automatic. The decision stays with a person, and a change needs a reason.

## Product decisions that shaped it

- **Improve the expert forecast instead of competing with it.** WattIf's own model averaged 4.08% error, well behind NESO. But it was wrong in different ways, so mixing about 20% of it into NESO's forecast beat both. The pass mark was written down before the test.
- **Lead with accuracy, not pounds saved.** Savings were the original success measure. A check showed that making a forecast deliberately worse could still "save" money through lucky prices, so the measure changed.
- **One recommendation, not two.** A second update at 09:45 was planned until I found NESO's forecast is already public at 08:45. One better number at 08:50 replaced it.
- **Say less.** The first dashboard was one long page. It became three, one for each reader, with the answer first.

## What I learned

1. **The success measure is a product decision.** The wrong one would have rewarded luck and hidden a weaker forecast.
2. **Check the assumption the plan rests on.** A wrong publication time had ruled out the most useful input. Correcting it improved the product more than any model change.
3. **A range is only useful if it's true.** The first "8 in 10" range was right 63% of the time. Correcting it against recent misses brought it to 77%.
4. **Study the worst day.** One January day made up nearly a third of the early model's cost. A main cause was comparing it with New Year's Day. Fixing that cut the miss by nearly half and lowered error in the weeks after holidays.
5. **AI needs a way to be wrong safely.** WattIf refuses to recommend on incomplete data, falls back when NESO's forecast is missing, and shows which version made each number.

## How it works

1. **Collect** demand, prices and weather forecasts published before 09:00.
2. **Forecast** a range for each half-hour with a machine-learning model, then mix in NESO's forecast.
3. **Simulate** 1,000 possible days of demand and prices.
4. **Recommend** the amount that keeps the cost of a bad outcome low.
5. **Log** the recommendation, the decision and the outcome in a record that can't be edited.

Built with Python, LightGBM, SQLite, Streamlit and Altair.

## Next

- Score live recommendations as they build up.
- Sit with trading analysts to test the workflow and when they would override it.
- Add plain-language explanations and an alert when accuracy slips.

## Run it

Needs [uv](https://docs.astral.sh/uv/). From the repo root:

```bash
uv sync
uv run wattif-pull       # download the source data
uv run wattif-build      # build the half-hourly table
uv run wattif-backtest   # forecast every past day, about 30 minutes
uv run wattif-decide     # purchases and cost
uv run wattif-blend      # mix in NESO's forecast
uv run wattif-evidence   # accuracy and cost against the alternatives
uv run wattif-log        # fill the decision log with past days
uv run wattif-tomorrow   # tomorrow's recommendation; start between 08:00 and 08:50 UK
uv run streamlit run app/streamlit_app.py
uv run pytest
```

## Data and assumptions

- **Demand and NESO's forecast:** NESO Open Data and the Elexon Insights API.
- **Prices:** Elexon. The Market Index price stands in for the day-ahead auction price.
- **Weather:** Open-Meteo, free non-commercial tier.
- **Supplier:** national demand scaled to a 5% share stands in for one supplier's customers.

More detail: [product brief](docs/decision-brief.md) · [evidence](docs/evidence.md) · [how NESO's forecast is mixed in](docs/blend.md) · [data](docs/data-report.md) · [decision log](docs/decision-log.md)

## Credits and licences

The code is under the [MIT License](LICENSE). The data keeps its own terms:

- Supported by National Energy SO Open Data, under the [NESO Open Data Licence](https://www.neso.energy/data-portal/neso-open-licence).
- Contains BMRS data © Elexon Limited copyright and database right 2026.
- [Weather data by Open-Meteo.com](https://open-meteo.com/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The source data has been combined and adapted. WattIf is an independent, non-commercial project and isn't endorsed by any of these organisations.
