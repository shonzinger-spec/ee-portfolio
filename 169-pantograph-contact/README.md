# Pantograph contact loss

## In plain words

**When does the collector separate from an oscillating wire?**

1. Represent a tensioned span by its first vertical mode and push a sprung shoe against it.
2. Integrate coupled accelerations with a compressive-only contact spring and periodic forcing.
3. Measure the fraction of samples with an open gap and integrate a decaying arc proxy. The stronger forcing separated the collector for about 92% of the run, outside the sustained contact regime.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#169)** · [Run data](../docs/data/169.json)

[![Pantograph contact loss](../docs/motion/169.gif)](https://shonzinger.com/lab/#169)

Wire and collector motion are magnified vertically. A red marker indicates separation.

## Reading the experiment

The horizontal axis is time (s). The plotted series are Wire, Shoe (mm). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | open percent | arc proxy seconds |
| --- | ---: | ---: |
| 30 N forcing | 0 | 0 |
| 210 N forcing | 91.8851 | 0.0473427 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(abs(w))<.1`

## Scope

Single-mode mechanics and a dimensionless arc indicator omit plasma physics. This is an educational model for study 169.
