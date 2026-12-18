# Solenoid travel and valve flow

## In plain words

**How does damping alter a valve’s opening transient?**

1. Apply a finite input pulse to a saturating magnetic actuator.
2. Couple flux buildup to a spring and damper and derive flow from the exposed opening under a varying pressure head.
3. Compare overshoot and the amount passed before the mechanism closes. With lighter damping the plunger overshot full opening, where the flow calculation clips its effective travel.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#195)** · [Run data](../docs/data/195.json)

[![Solenoid travel and valve flow](../docs/motion/195.gif)](https://shonzinger.com/lab/#195)

The plunger follows the stroke. The blue column expands with simulated flow.

## Reading the experiment

The horizontal axis is normalized time. The plotted series are Travel, Flow (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak travel | volume proxy |
| --- | ---: | ---: |
| Damping 1 | 1.09422 | 4.08213 |
| Damping 3 | 0.803697 | 4.2018 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(flow)<1 and max(x)>.6 and np.all(flow>=0)`

## Scope

Dimensionless benchtop model without friction, stops or plant-specific parameters. This is an educational model for study 195.
