# 76 — LEO orbit power balance

## In plain words

**Will a satellite recover enough charge before its next eclipse?**

1. The orbit model determines when Earth blocks sunlight. The power model compares what the panels generate with what the spacecraft consumes.
2. The battery supplies deficits and stores surplus energy, within limits on both charge and power. Its ending charge becomes the starting charge for the next interval.
3. Compare the lowest charge from orbit to orbit. In the example it falls a little each time, until the battery runs out after four days.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#76)** · [View the source data](output/power_trace.csv)

The first day of the run. Orbit phase comes from the power trace. The gold indicator disappears during eclipse. Distances are illustrative.

[![Orbital energy balance · Solar and Load · Time (h)](../docs/motion/76.gif)](https://shonzinger-spec.github.io/ee-portfolio/#76)

**Reading the results**

The solar trace falls to zero during eclipse. Compare each deficit with the later surplus and inspect the battery charge over several days. This satellite gets back about 17 Wh too little in each orbit. No single orbit looks wrong, but after 101 hours the battery is empty and part of the load is not supplied. Later the orbit turns, the time in shadow shortens, and the charge recovers. Enlarging the array from 3.4 to 3.5 m² prevents the shortfall.

## Implementation

A Python circular-orbit and battery-energy simulator. Orbit altitude, inclination, plane direction (RAAN) and the Sun's direction determine a cylindrical-shadow eclipse schedule. The plane turns as Earth's bulge pulls on it. Solar generation is integrated against a time-varying payload load and the battery's charge and power limits.

Lowest charge and lost load over 60 days, from [`output/sizing.csv`](output/sizing.csv):

| Array | Plane kept still (worst case) | Plane turning |
|---|---|---|
| 3.3 m² | runs short after 28 h | runs short after 28 h |
| 3.4 m² | runs short after 76 h | runs short after 101.5 h |
| 3.5 m² | never below 66% | never below 66% |

The array that just breaks even at the start is 3.455 m².

## Simulation output

![Power balance](output/power_balance.svg)

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m orbit --out output --altitude-km 550 --inclination-deg 51.6 --duration-days 7 --dt 10
```

Add `--fixed-plane` to keep the orbit at its worst angle, or `--raan-deg` to start at another. Outputs are a time series, one line per orbit (`orbits.csv`), the array comparison (`sizing.csv`), a summary and a plot. The negative gate breaks twenty-four rules one at a time and requires a test to fail for each.

## Limits

This is a circular-orbit, cylindrical Earth shadow, idealized power-balance model. The Sun's height above the equator is fixed during a run. It does not model an ephemeris, penumbra, panel articulation, detailed battery chemistry/thermal behavior, launch vehicle, radiation, or spacecraft qualification. All load and battery data are illustrative. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
