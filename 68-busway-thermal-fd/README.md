# 68 — busway finite-difference thermal model

## In plain words

**Where will a long power conductor run hottest when racks draw unequal loads?**

1. The model divides the conductor into short sections. Each section carries the current needed by the racks farther along the run.
2. It calculates resistive heating in each section, heat moving between neighbors and heat escaping to the air.
3. The temperature map shows where heat accumulates. Comparing the hottest point with the average reveals a local problem that a single temperature reading could miss.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#68)** · [View the source code](busway/model.py)

The bars show the hottest and coldest recorded nodes separately. Their positions are schematic.

[![Busway temperature · Hottest node and Coldest node · Time (s)](../docs/motion/68.gif)](https://shonzinger-spec.github.io/ee-portfolio/#68)

**Reading the results**

The hottest and coldest temperatures at each instant show the spread across the busway. The heatmap below adds location, so you can tell whether the hottest point stays in one section or moves as rack demand changes.

## Implementation

A Python one-dimensional transient heat solver for a 60 m overhead copper busway with uneven rack loads, downstream current accumulation, airflow-dependent convective cooling, and temperature-dependent copper I²R heating. A day is run first, so that the recorded day starts warm.

The peak is 90.2 °C at the feed end, at 14.9 h. It depends strongly on effects that are assumed or left out:

| Change | Peak |
|---|---|
| As modeled | 90.2 °C |
| AC resistance 10% higher | 97.9 °C |
| AC resistance 30% higher | 114.4 °C |
| Radiation from bare copper (emissivity 0.1) | 86.1 °C |
| Radiation from painted surfaces (emissivity 0.9) | 67.2 °C |
| Half the airflow | 106.8 °C |

## Simulation output

![Temperature heatmap](output/temperature_heatmap.svg)

## Run

Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m busway --out output --duration-hours 24 --dt 5 --dx 0.5
```

Outputs include a one-minute sampled temperature/current CSV, summary metrics, the table above, and an hourly temperature heatmap. The negative gate breaks nineteen rules one at a time and requires a test to fail for each. Model constants, boundary conditions, stability guard, and limits are documented in `docs/model.md`.

All results are synthetic model outputs. They are not equipment ratings, ampacity or code checks, thermal limits, or operating recommendations. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
