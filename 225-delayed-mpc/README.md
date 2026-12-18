# Predictive control with transport delay

## In plain words

**How early should a controller act when commands arrive late?**

1. Queue the control signal for several samples before applying it to a nonlinear tank model.
2. Optimize a bounded sequence over a rolling horizon with penalties for tracking error and sudden input changes.
3. Apply only the first move, then compare the response around each target change. With perfect preview, the longer delay added less than 0.002 to the RMS tracking error.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#225)** · [Run data](../docs/data/225.json)

[![Predictive control with transport delay](../docs/motion/225.gif)](https://shonzinger.com/lab/#225)

## Reading the experiment

The horizontal axis is sample. The plotted series are Output, Target (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | tracking rms |
| --- | ---: |
| Delay 2 | 0.0565699 |
| Delay 7 | 0.0576963 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(out)<.89 and abs(y-.4)<.01`

## Scope

Perfect model knowledge and a soft output ceiling simplify the constrained problem. This is an educational model for study 141.
