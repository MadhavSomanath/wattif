# WattIf

**A world model of tomorrow's electricity demand in Great Britain, built around one decision: how much should a supplier buy?**

WattIf simulates 1,000 ways tomorrow could unfold, half-hour by half-hour. It lets you change the weather to see what would happen, and recommends how much electricity to buy across all of those possible days.

**[Open the live map](https://madhavsomanath.github.io/wattif/)** to replay a past day, change the weather, and see what really happened.

[![The live map: a day plays over Great Britain, the weather is changed, then the plan is compared with what was used](docs/figures/map.gif)](https://madhavsomanath.github.io/wattif/)

*A recording of the live page replaying 18 November 2026. WattIf's miss that day was about typical.*

## The situation it models

A supplier buys most of tomorrow's electricity the day before. Any gap between what it bought and what its customers used is settled at a price it doesn't control, and that price can jump on cold, tight days. So by 09:00 someone has to commit to 48 half-hourly amounts for a day that hasn't happened yet.

A single forecast shows one version of that day. WattIf shows the spread of days that could happen, and what each would cost if the purchase turned out wrong.

## The world model

| Part | In WattIf |
|---|---|
| **What it knows** | Recent demand, the weather forecast, sunshine and wind, the calendar, and NESO's (the grid operator's) public forecast |
| **What it simulates** | 1,000 versions of tomorrow: demand for every half-hour, and the gap between the day-ahead and imbalance prices |
| **What you can change** | Temperature, sunshine and wind |
| **What you decide** | How much to buy for each half-hour |
| **What comes back** | The cost of that decision across all 1,000 days |

It covers one day ahead, and demand and price gaps only. It doesn't model power stations, the network or other countries' supply, and buying more or less doesn't move the simulated price.

## The live map

The map lets anyone use the world model without installing anything or knowing the energy market. It answers one question: how much electricity will Britain need tomorrow, and what changes that?

### What you can do

**See the day before it happens.** The clock runs from midnight to midnight. A short line says what is going on, such as "Britain is waking up". The orange line is how much WattIf would buy, and the shaded area is where the day is most likely to land.

![The day before: the plan for 18 November 2026 at 17:30](docs/figures/map-forecast.png)

**Change the weather.** Make it colder, warmer, sunnier, cloudier or windier. Here, 5° colder raises the amount from 790 to 839 GWh. The dotted line is the plan before the change.

![The same day made 5 degrees colder](docs/figures/map-colder.png)

**See what really happened.** White is what Britain used: 801 GWh, so the plan was 11 GWh short. The map now shows where wind supplied more of the electricity, and power moving to and from neighbouring countries.

![What really happened on 18 November 2026](docs/figures/map-happened.png)

You can pick any of 830 days, or jump to the coldest, the hottest or a random one. Each day has its own link, such as [8 January 2025](https://madhavsomanath.github.io/wattif/#2025-01-08).

### How it is made

1. **Replay each day.** For every tested day, the model gets only what was public by 09:00 the morning before.
2. **Run it six times.** Once with the real forecast and once for each weather change, with 1,000 simulated days each time.
3. **Check it.** The plan must match the one in the published test results. If any day differs, the build stops.
4. **Add what happened.** Real demand, regional wind and cable flows are joined on afterwards. That day's plan never uses them.
5. **Save and publish.** Each day becomes one small file, about 9 MB for all of them. GitHub Pages serves the page and the files.

`uv run wattif-site` does steps 1 to 4 and writes the files. The page only displays them and never works out a forecast itself.

### Why it works this way

| Choice | Reason |
|---|---|
| **One screen, few numbers** | It shows the world model at work. Accuracy, costs and method are in this README and the [evidence](docs/evidence.md). |
| **One line and a shaded area** | An earlier version drew dozens of simulated days. They were hard to read, and the shaded area shows the same spread. |
| **All of Britain, not one supplier** | National totals need no explanation. The dashboard scales the same plan down to one supplier with 5% of demand. |
| **No demand by town or region** | WattIf forecasts Britain as a whole, so regional figures would be invented. |
| **"What really happened" is separate** | It keeps what was known before the day apart from what was only known after it. |
| **Answers worked out beforehand** | The page opens quickly, costs nothing to host, and always matches the tested results. |
| **Past days only** | Each one can be compared with what really happened. Showing the real tomorrow would need the morning run to be automatic. |
| **A warning on extreme weather** | WattIf has rarely seen days below 0° or above about 23° on average. There, the page says the real change could be bigger. |

**What is drawn for effect:** the snow, wind, cloud and sun, and the city lights. The lights brighten together as Britain's total need rises, and don't show how much each city uses. Cable routes are approximate, and Shetland is moved closer to fit.

## How it works

1. **Collect** demand, prices and weather forecasts, using only what was public by 09:00 the day before.
2. **Forecast** a range for each half-hour with a machine-learning model, mixed with NESO's forecast. NESO's makes up about 80% of the mix.
3. **Simulate** 1,000 days. Half-hours are linked, so a day that starts high tends to stay high. Price gaps are drawn from the last year of real ones.
4. **Recommend** an amount for each half-hour: it looks at the cost that 3 in 4 simulated days stay under, and picks the amount that makes it lowest.
5. **Decide.** A person accepts the amount or changes it, and a change needs a reason.
6. **Log** the recommendation, the decision and the outcome, so they can be compared later.

## How close it is to reality

Tested on 831 past days, September 2024 to December 2026:

| Check | Result |
|---|---|
| Average error of the middle forecast | 2.73% |
| Average error of the amount it recommends buying | 2.96% |
| Half-hours inside the "8 in 10" range | 78% |
| Whole days inside the "8 in 10" range | 88%, so this range is wider than it should be |
| Colder winter days raise demand, and summer sun lowers it | Yes, checked by automated tests |

For scale, NESO's forecast as shown by 09:00 averaged 2.87% error, and buying the same as last week averaged 8.2%. The recommended amount sits slightly off the middle on purpose, to lower the cost of being wrong.

These are past-day tests, and some design choices were made using the same period. The live record has only just started, so it can't confirm them yet. [Full evidence](docs/evidence.md).

## The dashboard

The dashboard is the working tool for a supplier's analyst and runs on your own computer.

![WattIf: possible days unfolding, a cold-snap test, and the recommendation against actual use](docs/figures/wattif.gif)

*An animated walkthrough using WattIf's figures for 9 December 2026, replayed with only the data available that morning.*

| Page | For | Answers |
|---|---|---|
| **Overview** | Leader | What is recommended, has it been decided, and what could a bad day cost? |
| **Decide** | Analyst | How could the day go, where is it least sure, and what if the weather changes? |
| **Track record** | Anyone checking | How close was it on any past day? |

## Decisions that shaped it

- **Simulate days, not just a number.** The decision depends on how wrong a forecast could be and what that would cost, so the range matters as much as the middle.
- **Use the best public forecast as an input.** WattIf's own model averaged 4.08% error. Mixed with NESO's, it does better than alone.
- **Lead with accuracy, not pounds saved.** Making a forecast deliberately worse could still "save" money through lucky prices, so savings can't be the main measure.
- **Keep a person in charge.** Weather tests are labelled "Test only" and never change the real amount.
- **One recommendation a day.** A planned second update was dropped because NESO's forecast is already public at 08:45.

## What the project taught

1. **The success measure is a product decision.** The wrong one would have rewarded luck.
2. **Check the assumption the plan rests on.** A wrong publication time had ruled out the most useful input.
3. **A range has to be tested like a forecast.** The first "8 in 10" range held only 64% of the time. Correcting it with recent misses brought that to 77%.
4. **Study the worst day.** One January day was badly missed because the model compared it with New Year's Day. Fixing that cut the average miss from 3.8 to 2.1 GW.

## Where it falls short

- **Prices don't react to weather tests,** so a cold-snap test understates the risk of a cold, tight day.
- **Extreme days are capped.** About 7% of real half-hours fell outside anything the simulator could draw.
- **The buying rule hasn't reduced the cost of the worst days.** On average it cost slightly less than buying the middle forecast.
- **No proven saving against simply buying NESO's forecast.**
- **The workflow comes from public sources** and hasn't been tested with trading analysts.

## Next

- Score live recommendations as they build up.
- Make prices respond to weather and tight supply.
- Refit how half-hours move together, and widen the extremes.
- Test the workflow with trading analysts.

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
uv run wattif-site       # rebuild the public map's saved days in site/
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
- Regional wind on the map by the [Carbon Intensity API](https://carbonintensity.org.uk/), also under CC BY 4.0.

The source data has been combined and adapted. WattIf is an independent, non-commercial project and isn't endorsed by any of these organisations.
