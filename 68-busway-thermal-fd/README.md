# Prompt 68 — busway finite-difference thermal model

## In plain words

Current in a busway section depends on the racks it supplies farther down the line. This model divides the conductor into sections, calculates their electrical losses and follows how heat moves between neighboring sections and into the air.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#68)** · [View the source code](busway/model.py)

The bars show the hottest and coldest recorded nodes separately. Their positions are schematic.

[![Busway temperature · Hottest node and Coldest node · Time (s)](../docs/motion/68.gif)](https://shonzinger-spec.github.io/ee-portfolio/#68)

**Reading the results**

The hottest and coldest temperatures at each instant show the spread across the busway. The heatmap below adds location, so you can tell whether the hottest point stays in one section or moves as rack demand changes.

## Implementation

A Python one-dimensional transient heat solver for a 60 m overhead copper busway with uneven rack loads, downstream current accumulation, airflow-dependent convective cooling, and temperature-dependent copper I²R heating.

## Simulation output

![Temperature heatmap](output/temperature_heatmap.svg)

## Run

Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m busway --out output --duration-hours 24 --dt 5 --dx 0.5
```

Outputs include a one-minute sampled temperature/current CSV, summary metrics, and hourly spatial temperature heatmap SVG. Model constants, boundary conditions, stability guard, and limits are documented in `docs/model.md`.

All results are synthetic model outputs. They are not equipment ratings, ampacity or code checks, thermal limits, or operating recommendations.
