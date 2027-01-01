# 78 — RTG isotope and thermocouple decay model

## In plain words

**Why can a spacecraft power source lose electrical output faster than it loses heat?**

1. The model follows radioactive heat production over 50 years and finds the temperature difference at which the heat leaving the converter equals the heat entering it.
2. The temperature difference produces a voltage. Internal resistance and the connected load determine how much useful power reaches the output.
3. Compare the heat and electrical power curves. Less heat means a smaller temperature difference, and that means a smaller share of the heat becomes electricity. Aging parts reduce it further.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#78)** · [View the source data](output/mission_curve.csv)

Color compares the hot and cold sides of the thermoelectric generator on one scale.

[![Radioisotope power decay · Hot side and Cold side · Time (years)](../docs/motion/78.gif)](https://shonzinger-spec.github.io/ee-portfolio/#78)

**Reading the results**

The cold side stays at 180 K in this scenario while the hot side cools. Compare that narrowing temperature gap with the electrical power curve below. What is left, compared with the start:

| Year | Heat | Electricity, if parts never aged | Electricity |
|---|---|---|---|
| 10 | 92% | 88% | 85% |
| 20 | 85% | 77% | 73% |
| 50 | 67% | 51% | 45% |

## Implementation

A 50-year Python RTG performance model coupling Pu-238 activity and heat decay to a heat balance across the thermocouples, Seebeck and resistance changes with temperature and age, and matched-load electrical output.

## Simulation output

![Decay curve](output/decay_curve.svg)

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m rtg --out output --mission-years 50 --half-life-years 87.7 --step-years 0.1
```

The run writes mission-year samples, summary metrics, and curves of heat and electrical power, with and without aging. The negative gate breaks twenty rules one at a time and requires a test to fail for each.

## Limits

Thermocouple properties and aging coefficients, the fixed 180 K cold side, pure Pu-238 mass, pair count, and initial electrical calibration are illustrative assumptions. This is not a specific RTG design, nuclear-fuel inventory, radiation/safety analysis, mission power guarantee, or flight qualification. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
