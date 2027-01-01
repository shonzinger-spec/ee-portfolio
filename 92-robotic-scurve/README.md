# Robotic joint S-curve motion planner (simulated, open source)

## In plain words

**How can a robot start and stop without a sudden jolt?**

1. The planner takes a travel distance and limits on speed, acceleration and how quickly acceleration can change.
2. It divides each move into intervals that build acceleration gradually, hold speed where possible, and bring the joint back to rest.
3. Compare a short move with a long one. The shorter move can begin braking before it reaches the allowed top speed.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#92)** · [View the source code](scurve/__main__.py)

A two-link example interprets the planned joint positions as radians. The line traces the combined motion.

[![S-curve motion planning · Joint 1 and Joint 2 · Time (s)](../docs/motion/92.gif)](https://shonzinger-spec.github.io/ee-portfolio/#92)

**Reading the results**

Compare the two position traces near the start and end of the move. Both joints have covered the same share of their move at every moment, so the joint positions follow a straight line. The velocity, acceleration and jerk plots below show which limits shape each part of the motion.

## Implementation

Prompt 92: plans rest-to-rest joint moves using the classical seven-segment constant-jerk profile. One progress curve from 0 to 1 is planned as fast as every joint's velocity, acceleration, and jerk limits allow, and all joints follow it. With `--independent`, each joint keeps its own profile and the shorter ones are only slowed to finish together. Exact constant-jerk integration produces sampled position, velocity, acceleration, and jerk in CSV; the CLI also writes a JSON summary and plot.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Scurve trajectory](docs/img/scurve_trajectory.png)

## Run

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/scurve-mpl PYTHONPATH=. python -m scurve --output output
MPLCONFIGDIR=/tmp/scurve-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 22 rules one at a time
```

Edit `examples/two_joint_move.json` or pass another JSON file with `--input`. Each joint has `name`, `start_position`, `target_position`, `max_velocity`, `max_acceleration`, and `max_jerk`. `--sample-period` controls exported interval in seconds; the move is slowed by less than one interval so that it ends exactly on the last row. Units are user-defined but must be consistent per move, e.g. radians, rad/s, rad/s², rad/s³.

This is a synthetic kinematic planner with zero initial/final velocity and acceleration. It is not a safety-rated motion controller, torque model, collision checker, coupled manipulator dynamics solver, or hardware-validated controller. Jerk is piecewise constant and steps at segment boundaries. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
