# Multi-axis CNC DDA path planner (simulated, open source)

## In plain words

**How can two stepper motors draw a diagonal when they need different numbers of steps?**

1. The planner converts each segment between waypoints into whole motor steps and a direction for each axis.
2. It distributes the smaller axis move across the larger one, carrying fractional progress forward until another step is due.
3. Plot both coordinates together. Uneven spacing in one motor’s pulse train can be exactly what keeps the tool near the intended line.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#100)** · [View the plotting code](scripts/plot_results.py)

The cutter follows the recorded X and Y coordinates. The bright line shows the completed path.

[![CNC interpolation · X and Y · Time (s)](../docs/motion/100.gif)](https://shonzinger-spec.github.io/ee-portfolio/#100)

**Reading the results**

Compare the staircases for X and Y. Each step corresponds to a commanded position change. The path plot below shows how those discrete moves approximate each segment, including segments where one axis reverses direction. No step is more than half a step away from the ideal line.

## Implementation

Prompt 100: converts an arbitrary sequence of axis-coordinate waypoints into synchronized integer step/direction events using a multi-axis DDA accumulator. Waypoints are quantized to configured steps per unit. Each straight segment receives a triangular or trapezoidal rest-to-rest path-speed profile under a requested feed and acceleration, the machine's limits for both, and per-axis speed caps. The caps hold for the closest two steps of an axis, not only for its average speed. The CLI writes pulse events, segment summaries, and axis-position plots.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Dda path](docs/img/dda_path.png)

## Run

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/cnc-mpl PYTHONPATH=. python -m cncdda --output output
MPLCONFIGDIR=/tmp/cnc-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

Edit [examples/path.json](examples/path.json) for axis names, steps per unit, travel limits, rates, and any vector waypoint path. The coordinate units must be consistent across axes (the example uses millimeters).

This creates an ideal pulse schedule only; it does not emit electrical signals or control a machine. Each segment stops at its endpoints; there is no corner blending. Pulse width/timing requirements, servo behavior, torque, jerk, following error, machine dynamics, workholding, tooling, collision checking, and safety interlocks are out of scope. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
