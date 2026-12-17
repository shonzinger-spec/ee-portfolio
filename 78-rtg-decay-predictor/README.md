# Prompt 78 — RTG isotope and thermocouple decay model

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#78)**

[![Radioisotope power decay · Hot side and Cold side · Time (years)](../docs/motion/78.gif)](https://shonzinger-spec.github.io/ee-portfolio/#78)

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
