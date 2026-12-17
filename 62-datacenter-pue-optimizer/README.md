# Data-center PUE optimization engine

## In plain words

Cooling a data center consumes part of the power delivered to the building. This optimizer uses hourly weather and computing demand to compare cooling configurations, including periods when outdoor conditions allow the economizer to carry part of the load.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#62)** · [View the source data](output/dispatch.csv)

The rack faces compare dry and wet bulb temperatures, from blue to orange.

[![Data center energy efficiency · Dry bulb and Wet bulb · Time (h)](../docs/motion/62.gif)](https://shonzinger-spec.github.io/ee-portfolio/#62)

**Reading the results**

Compare dry-bulb and wet-bulb temperatures across the day. Their separation helps explain why two hours with similar outdoor temperatures can offer different cooling opportunities. The dispatch table records equipment choices and power usage effectiveness for each hour.

## Implementation

Prompt 62: an hourly forecast optimizer that maps IT load, outdoor dry-bulb temperature, and humidity to wet-bulb conditions, then chooses tower speed/cell count, water-side economizer contribution, and staged chiller operation under capacity limits. A dynamic program minimizes cooling energy plus configurable equipment-switching penalties over the forecast.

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

See [model notes](docs/model.md), [references](docs/references.md), [verification evidence](docs/verification.log), and the [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
