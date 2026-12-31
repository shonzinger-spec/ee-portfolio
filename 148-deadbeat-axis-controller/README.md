# Saturated deadbeat motion-axis controller

## In plain words

**Can a motorized axis reach a new position in just two controller updates?**

1. The ideal model uses the current position and velocity to calculate an acceleration that moves the axis toward its target.
2. The next command removes the remaining velocity. The simulated hardware then repeats the exercise with discrete command levels and an acceleration limit.
3. Compare the ideal two-update response with the limited one. If the requested acceleration is unavailable, two updates are not enough. The controller then accelerates as hard as it may and brakes in time to stop at the target.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#148)** · [View the source data](output/demo/axis_trace.csv)

Compare the commanded and actual position along two parallel slides.

[![Deadbeat positioning · Reference and Position · Time (s)](../docs/motion/148.gif)](https://shonzinger-spec.github.io/ee-portfolio/#148)

**Reading the results**

Compare the requested position with the actual trajectory. Where they separate, inspect the raw and applied acceleration columns. They show where the two-update request exceeded the limit and what was applied instead.

## Implementation

A simulated, open-source discrete double-integrator motion axis with a discrete time-optimal law, signed integer DAC output, strict acceleration saturation, and trace export. For small moves the law is the pole-at-zero state feedback that reaches a constant position in two updates. For larger moves it follows the fastest path the acceleration limit allows.

| Move in the example | Updates to settle | Overshoot | Simply clipping the two-update law |
|---|---|---|---|
| 0.2 mm | 2 | none | 2 updates, none |
| 19.8 mm | 16 | 0.007 mm | 51 updates, 12.6 mm |
| −15 mm | 14 | 0.020 mm | 54 updates, 10.6 mm |

```bash
python -m pip install -r requirements.txt
python -m deadbeat --scenario examples/axis.json --output output/demo
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

All axis values are synthetic. See [model notes](docs/model.md), [verification record](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md). This simulation is not a machine controller or motion-safety certification.

## Simulation output

![Overview](output/demo/overview.svg)
