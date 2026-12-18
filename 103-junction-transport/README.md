# Carrier transport through a PN junction

## In plain words

**How does forward bias change the depleted region?**

1. Place opposite fixed charges on either side of a one-dimensional junction with neutral ohmic contacts.
2. Solve Poisson and both continuity equations together using exponential fitting for drift and diffusion at each face.
3. Compare the carrier crossover and check that current stays constant along the mesh. Current was effectively zero at equilibrium and tripled between one and two thermal volts.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#103)** · [Run data](../docs/data/103.json)

[![Carrier transport through a PN junction](../docs/motion/103.gif)](https://shonzinger.com/lab/#103)

The two rows show electron and hole densities along the junction. A marker follows the sample.

## Reading the experiment

The horizontal axis is position (debye lengths). The plotted series are Electrons, Holes (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | current | flux spread |
| --- | ---: | ---: |
| 0 thermal volts | -4.10852e-14 | 3.16247e-12 |
| 1 thermal volts | 0.0750696 | 4.62975e-09 |
| 2 thermal volts | 0.225024 | 2.32771e-09 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `sol.success and np.ptp(current)<1e-6`

## Scope

Scaled densities, Boltzmann statistics and no recombination describe a short ideal junction. This is an educational model for study 103.
