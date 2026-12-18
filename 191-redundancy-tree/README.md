# Common causes in a voting system

## In plain words

**When does adding a redundant channel stop helping?**

1. Give three interchangeable channels independent exponential lifetimes and a shared failure event.
2. Evaluate the two-out-of-three fault tree and sample both the second independent failure and the shared event.
3. Check the analytic curve against 100,000 random system lifetimes. Both analytic curves agreed with the sampled probabilities to within 0.001 over this run.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#191)** · [Run data](../docs/data/191.json)

[![Common causes in a voting system](../docs/motion/191.gif)](https://shonzinger.com/lab/#191)

## Reading the experiment

The horizontal axis is time (relative). The plotted series are With common cause, Independent (probability). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | maximum sampling error | final probability |
| --- | ---: | ---: |
| Shared rate 0.005 | 0.000855148 | 0.095751 |
| Shared rate 0.04 | 0.000869297 | 0.156884 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `difference<.01 and np.all(fail>=base-1e-12)`

## Scope

Illustrative non-repairable system with arbitrary rates. No plant qualification or safety integrity claim. This is an educational model for study 191.
