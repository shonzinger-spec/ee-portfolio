# Prompt 70 — ground-grid voltage screening tool

## In plain words

A ground fault can raise the soil potential unevenly across a site. This model calculates a surface map, then examines the voltage differences associated with movement across the ground and contact with the modeled grid.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#70)** · [View the source data](output/surface_profile.csv)

Height represents surface voltage. The highlighted slice follows the selected x coordinate.

[![Ground grid voltage · Surface voltage · y (m)](../docs/motion/70.gif)](https://shonzinger-spec.github.io/ee-portfolio/#70)

**Reading the results**

Choose an x position to inspect a slice along the y axis. A steep part of the curve means nearby points have different potentials. The output table distinguishes surface potential from the model’s separate step and touch estimates.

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

The default run emits a spatial CSV, a two-panel SVG, and summary metrics. IEEE 80-style tolerable touch/step and uniform-soil Sverak resistance equations are implemented with explicit simplifications.

**This is not an IEEE 80 compliance, grounding-design, or safety-approval tool.** Its multi-layer reduction and spatial current distribution are simplified screening assumptions. Real substation grounding requires measured soil data, fault-current split analysis, full standard application, field validation, and a qualified engineer.
