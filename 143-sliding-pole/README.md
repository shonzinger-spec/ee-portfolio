# Sliding-mode pendulum stabilization

## In plain words

**Can a bounded actuator recover an upright pendulum after a push?**

1. Release an inverted pendulum with an initial tilt and add a short disturbance.
2. Combine angular velocity and angle into a sliding surface and saturate the corrective torque inside a boundary layer.
3. Compare the return to vertical as the boundary width changes. The wider band allowed more than twice the rebound following the push.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#143)** · [Run data](../docs/data/143.json)

[![Sliding-mode pendulum stabilization](../docs/motion/143.gif)](https://shonzinger.com/lab/#143)

The angle is measured from upright. The rod follows the simulated pendulum.

## Reading the experiment

The horizontal axis is time (s). The plotted series are Angle, Vertical (rad). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | rebound rad | final rad |
| --- | ---: | ---: |
| Band 0.05 | 0.0315985 | 6.86802e-06 |
| Band 0.8 | 0.0785276 | 4.41624e-05 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(a[-1])<.002`

## Scope

Normalized inertia and direct torque exclude linkage play and motor lag. This is an educational model for study 143.
