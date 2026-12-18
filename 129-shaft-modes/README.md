# Turbine shaft resonance screening

## In plain words

**When does an electrical resonance approach a mechanical mode?**

1. Connect three inertias through two flexible shaft sections.
2. Extract oscillatory eigenvalues from the damped state matrix and sweep the series capacitor fraction.
3. Locate the closest approach between the lower shaft frequency and the complementary grid frequency. The stiffer shaft moved the crossing from roughly 59% to 50% compensation.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#129)** · [Run data](../docs/data/129.json)

[![Turbine shaft resonance screening](../docs/motion/129.gif)](https://shonzinger.com/lab/#129)

## Reading the experiment

The horizontal axis is series compensation (%). The plotted series are Electrical complement, Torsional mode (Hz). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | crossing percent | mode Hz |
| --- | ---: | ---: |
| 18000 shaft stiffness | 59.4411 | 13.7255 |
| 30000 shaft stiffness | 49.6266 | 17.7197 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `poles.real.max()<1e-6 and abs(f-mode).min()<.1`

## Scope

A frequency crossing alone cannot establish instability. This is an educational model for study 129.
