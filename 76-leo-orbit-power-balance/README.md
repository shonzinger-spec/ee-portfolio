# Prompt 76 — LEO orbit power balance

## In plain words

A spacecraft continues drawing power while it passes through Earth’s shadow. The simulation uses the orbit geometry to determine when solar production stops, then tracks the battery as it supplies the load and recharges in sunlight.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#76)** · [View the source data](output/power_trace.csv)

Orbit phase comes from the power trace. The gold indicator disappears during eclipse. Distances are illustrative.

[![Orbital energy balance · Solar and Load · Time (h)](../docs/motion/76.gif)](https://shonzinger-spec.github.io/ee-portfolio/#76)

**Reading the results**

The solar trace falls to zero during eclipse. Compare each deficit with the later surplus and inspect the battery state of charge over several orbits. A brief surplus alone does not establish that the battery recovers before the next eclipse.

## Implementation

A Python circular-orbit and battery-energy simulator. Orbit altitude, inclination, RAAN, and a fixed Sun direction determine a cylindrical-shadow eclipse schedule; solar generation is integrated against a time-varying payload load and battery charge/discharge limits.

## Simulation output

![Power balance](output/power_balance.svg)

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m orbit --out output --altitude-km 550 --inclination-deg 51.6 --duration-days 3 --dt 10
```

Outputs include a sampled time-series CSV, orbit/battery summary, and SVG power/SOC plot.

## Limits

This is a circular-orbit, cylindrical Earth shadow, idealized power-balance model. It does not model an ephemeris, Earth oblateness, penumbra, panel articulation, detailed battery chemistry/thermal behavior, launch vehicle, radiation, or spacecraft qualification. All load and battery data are illustrative.
