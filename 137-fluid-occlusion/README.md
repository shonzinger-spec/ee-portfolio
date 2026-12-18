# Delayed fluid-loop recovery

## In plain words

**Why does pressure dip when a blocked outlet reopens?**

1. Simulate a compliant chamber and a delayed inlet responding to a sudden outflow surge.
2. Estimate the next outflow from the measured rate and propagate pressure through the inlet queue.
3. Compare the minimum pressure with and without predictive compensation. Prediction actually worsened the minimum from 0.80 to 0.73 because the estimator lagged the abrupt reopening.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#137)** · [Run data](../docs/data/137.json)

[![Delayed fluid-loop recovery](../docs/motion/137.gif)](https://shonzinger.com/lab/#137)

## Reading the experiment

The horizontal axis is normalized time. The plotted series are Pressure, Setpoint (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | minimum | peak |
| --- | ---: | ---: |
| Feedback | 0.79618 | 1.18386 |
| Predictive | 0.733196 | 1.1052 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `min(out)>0 and abs(out[-1]-1)<.01`

## Scope

Synthetic hydraulic analogy with arbitrary units and no medical calibration. This is an educational model for study 137.
