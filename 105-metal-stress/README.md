# Interconnect wear at a constriction

## In plain words

**Where does a pulsed current concentrate wear?**

1. Route the same pulse train through a narrow neck and a smaller via cross section.
2. Accumulate a current-density-squared Black-law damage ratio with a local Arrhenius temperature factor.
3. Compare the predicted hotspot with a constant-width line carrying identical current. Widening the neck moved the limiting section to the via. The large damage ratios depend strongly on the assumed thermal law.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#105)** · [Run data](../docs/data/105.json)

[![Interconnect wear at a constriction](../docs/motion/105.gif)](https://shonzinger.com/lab/#105)

Trace width represents cross section, including the via equivalent. Color encodes cumulative wear.

## Reading the experiment

The horizontal axis is distance (µm). The plotted series are Damage, Uniform line (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak ratio | hotspot um |
| --- | ---: | ---: |
| Neck 45% | 722.412 | 40.5 |
| Neck 80% | 25.4428 | 83.5 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.all(damage>=base) and damage.argmax()==area.argmin()`

## Scope

Relative exposure only. Atom transport and absolute failure times require process data. This is an educational model for study 105.
