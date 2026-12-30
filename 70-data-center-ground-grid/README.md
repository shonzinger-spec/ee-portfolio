# 70 — ground-grid voltage screening tool

## In plain words

**How uneven is the ground voltage around a buried electrical grid?**

1. The study combines an assumed fault current with soil properties and the arrangement of buried conductors and rods.
2. It estimates the surface voltage at a grid of locations and compares points one stride apart and equipment within reach, inside the grid and just outside it.
3. A steep change over a short distance can matter more than the absolute voltage at one point. The map is a screening example for the assumed soil model.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#70)** · [View the source data](output/surface_profile.csv)

Height represents surface voltage. The highlighted slice follows the selected x coordinate.

[![Ground grid voltage · Surface voltage · y (m)](../docs/motion/70.gif)](https://shonzinger-spec.github.io/ee-portfolio/#70)

**Reading the results**

Choose an x position to inspect a slice along the y axis. A steep part of the curve means nearby points have different potentials. The output table distinguishes surface potential from the model’s separate step and touch estimates. The highest values are just outside the grid, where the ground voltage falls away fastest.

## Implementation

A Python educational screening calculator that accepts layered apparent soil resistivity inputs, grid geometry, rods, ground-fault current and current split, and maps approximate surface/touch/step voltages.

## Simulation output

![Grounding map](output/grounding_map.svg)

## Run

Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m groundgrid --out output
```

The default run emits a spatial CSV, a two-panel SVG, and summary metrics. In the default case the highest touch voltage is 19.9 kV and the highest step voltage 3.4 kV, about 31 and 1.6 times the tolerable values. Touch voltage is left blank where the grid is out of reach. See the [method](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log). IEEE 80-style tolerable touch/step and uniform-soil Sverak resistance equations are implemented with explicit simplifications.

**This is not an IEEE 80 compliance, grounding-design, or safety-approval tool.** Its multi-layer reduction and spatial current distribution are simplified screening assumptions. Real substation grounding requires measured soil data, fault-current split analysis, full standard application, field validation, and a qualified engineer.
