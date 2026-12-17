# Prompt 70 — ground-grid voltage screening tool

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#70)**

[![Ground grid voltage · Surface voltage · y (m)](../docs/motion/70.gif)](https://shonzinger-spec.github.io/ee-portfolio/#70)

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
