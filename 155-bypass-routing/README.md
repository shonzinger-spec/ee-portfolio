# Bypass loop layout audit

## In plain words

**How much does a layer change cost in a bypass loop?**

1. Parse a synthetic KiCad board fragment with a power pad, a capacitor pad and optional vias.
2. Sweep separation and compare a plane-return strip estimate plus a fixed via allowance against a 1 nH budget.
3. Inspect the longest passing route for each layer choice. The two vias consume 70% of the assumed budget before any length is added.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#155)** · [Run data](../docs/data/155.json)

[![Bypass loop layout audit](../docs/motion/155.gif)](https://shonzinger.com/lab/#155)

Move the capacitor away from the chip. The two-via case routes beneath the board.

## Reading the experiment

The horizontal axis is capacitor distance (mm). The plotted series are Loop estimate, Budget (nH). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | max passing mm |
| --- | ---: |
| 0 vias | 3.92658 |
| 2 vias | 1.18671 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `ic[3][2]==cap[3][2] and track[4][1]==ic[3][2][1]`
- `np.all(np.diff(estimates)>0)`

## Scope

Straight routing, fixed return spacing and a lumped via term omit fringing and mutual coupling. This is an educational model for study 155.
