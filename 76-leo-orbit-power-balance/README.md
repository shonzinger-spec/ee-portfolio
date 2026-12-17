# Prompt 76 — LEO orbit power balance

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#76)**

[![Orbital energy balance · Solar and Load · Time (h)](../docs/motion/76.gif)](https://shonzinger-spec.github.io/ee-portfolio/#76)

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
