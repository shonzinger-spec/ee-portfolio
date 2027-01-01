# Data-center PUE optimization engine

## In plain words

**When can outside air reduce the cost of cooling a data center?**

1. An hourly forecast supplies equipment load, air temperature and humidity. The model estimates how much cooling evaporation can provide.
2. It compares feasible cooling settings for the same workload and estimates the extra facility power each needs. Outside air can do part of the work even when it is too warm to do all of it.
3. Divide facility power by computing power to compare overhead. Two hours with the same air temperature can have different cooling costs because humidity changes the available cooling.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#62)** · [View the source data](output/dispatch.csv)

The rack faces compare dry and wet bulb temperatures, from blue to orange.

[![Data center energy efficiency · Dry bulb and Wet bulb · Time (h)](../docs/motion/62.gif)](https://shonzinger-spec.github.io/ee-portfolio/#62)

**Reading the results**

Compare dry-bulb and wet-bulb temperatures across the day. Their separation helps explain why two hours with similar outdoor temperatures can offer different cooling opportunities. The dispatch table records equipment choices and power usage effectiveness for each hour.

## Implementation

Prompt 62: an hourly forecast optimizer that maps IT load, outdoor dry-bulb temperature, and humidity to wet-bulb conditions, then chooses tower speed/cell count, water-side economizer contribution, and staged chiller operation under capacity limits. A dynamic program minimizes cooling energy plus configurable equipment-switching penalties over the forecast.

| Two synthetic days | Cooling energy |
|---|---|
| Planned | 2,110 kWh |
| Best choice for each hour alone | 2,109 kWh, with 7 kWh more in switching penalties |
| One fixed tower setting, 3 cells at half speed | 2,300 kWh |
| Without outside-air cooling | 7,027 kWh |

Average PUE is 1.07. Almost all of the benefit comes from using outside air; looking ahead adds very little.

The example profile is synthetic, and equipment curves are illustrative assumptions. This is not a calibrated facility model or a claim of real-world energy savings.

## Simulation output

![Pue dispatch](output/pue_dispatch.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m dcpue --profile data/example_profile.csv --out output
python3 -m pytest
./tests/negative_gate.sh
```

The negative gate breaks twenty-two rules one at a time and requires a test to fail for each. See the [model notes](docs/model.md), [references](docs/references.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
