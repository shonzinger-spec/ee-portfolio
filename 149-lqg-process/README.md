# Coupled process regulation with LQG

## In plain words

**How much actuator effort does faster disturbance rejection cost?**

1. Discretize a coupled two-input process and observe both outputs through noisy sensors.
2. Solve separate Riccati equations for state feedback and steady-state estimation.
3. Replay identical disturbances and compare output error against control effort. Increasing the penalty on control effort raised output variability from 0.10 to 0.17.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#149)** · [Run data](../docs/data/149.json)

[![Coupled process regulation with LQG](../docs/motion/149.gif)](https://shonzinger.com/lab/#149)

## Reading the experiment

The horizontal axis is time (s). The plotted series are Channel A, Channel B (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | rms output | rms input |
| --- | ---: | ---: |
| Effort weight 0.1 | 0.100132 | 0.151971 |
| Effort weight 4 | 0.168397 | 0.0492604 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(abs(np.linalg.eigvals(A-B@K)))<1`

## Scope

Linear dynamics with unlimited actuator authority. This is an educational model for study 149.
