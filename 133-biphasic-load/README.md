# Adaptive biphasic discharge into a dummy load

## In plain words

**Can a pulse stop at the same remaining energy as the load changes?**

1. Start with a charged capacitor and a synthetic resistor that changes with terminal voltage.
2. Integrate the nonlinear discharge, reverse polarity at a voltage crossing and disconnect at the energy threshold.
3. Check that energy removed by the resistor matches the drop in stored energy. The largest load took over three times as long as the smallest to reach cutoff.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#133)** · [Run data](../docs/data/133.json)

[![Adaptive biphasic discharge into a dummy load](../docs/motion/133.gif)](https://shonzinger.com/lab/#133)

## Reading the experiment

The horizontal axis is normalized time. The plotted series are Terminal voltage, Stored energy (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | active duration | remaining fraction |
| --- | ---: | ---: |
| Load ×0.6 | 0.62 | 0.158866 |
| Load ×1.4 | 1.45 | 0.159311 |
| Load ×2 | 2.07 | 0.159781 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(1-energy-v*v)<.02 and .38<v<=.4`

## Scope

Dimensionless bench analogy only. No patient parameters or therapeutic settings. This is an educational model for study 133.
