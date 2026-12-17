# 78 — RTG isotope and thermocouple decay model

## In plain words

**Why can a spacecraft power source lose electrical output faster than it loses heat?**

1. The model follows radioactive heat production over 50 years and estimates temperatures on the two sides of a thermoelectric converter.
2. The temperature difference produces a voltage. Internal resistance and the connected load determine how much useful power reaches the output.
3. Compare the heat and electrical power curves. As the temperature difference shrinks, the converter’s ability to turn the remaining heat into electricity changes too.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#78)** · [View the source data](output/mission_curve.csv)

Color compares the hot and cold sides of the thermoelectric generator on one scale.

[![Radioisotope power decay · Hot side and Cold side · Time (years)](../docs/motion/78.gif)](https://shonzinger-spec.github.io/ee-portfolio/#78)

**Reading the results**

The cold side stays at 180 K in this scenario while the hot side cools. Compare that narrowing temperature gap with the electrical power curve below to see how the conversion model changes the long-term output.

## Implementation

A 50-year Python RTG performance model coupling Pu-238 activity and heat decay to a reduced thermocouple Seebeck/resistance drift model and matched-load electrical output.

## Simulation output

![Decay curve](output/decay_curve.svg)

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m rtg --out output --mission-years 50 --half-life-years 87.7 --step-years 0.1
```

The run writes mission-year samples, summary metrics, and normalized heat/Seebeck/electrical curves.

## Limits

Thermocouple aging coefficients, thermal-gradient scaling, pure Pu-238 mass, pair count, and initial electrical calibration are illustrative assumptions. This is not a specific RTG design, nuclear-fuel inventory, radiation/safety analysis, mission power guarantee, or flight qualification.
