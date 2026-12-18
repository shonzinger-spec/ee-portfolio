# Three-level traction inverter

## In plain words

**How does switching frequency affect phase current ripple?**

1. Generate balanced sinusoidal commands and inject a common offset centered on the available DC bus.
2. Compare each command with two adjacent carrier bands and integrate the floating-neutral RL load.
3. Inspect phase currents and check that their sum stays near zero. Both cases reached about 305 A. Zoom in to see switching detail that peak current alone misses.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#165)** · [Run data](../docs/data/165.json)

[![Three-level traction inverter](../docs/motion/165.gif)](https://shonzinger.com/lab/#165)

## Reading the experiment

The horizontal axis is time (ms). The plotted series are Phase A, Phase B (A). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak A | switches |
| --- | ---: | ---: |
| 1200 Hz | 304.975 | 281 |
| 2400 Hz | 304.788 | 569 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.max(abs(currents.sum(1)))<1e-8 and len(np.unique(pole))==3`

## Scope

An RL stand-in excludes rotor dynamics, neutral-point drift and semiconductor losses. This is an educational model for study 165.
