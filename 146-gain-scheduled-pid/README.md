# Gain-scheduled PID pump simulation

## In plain words

**Why does a pump respond well at one flow rate and poorly at another?**

1. The pump model changes its sensitivity and response time with the operating point.
2. The controller looks up feedback settings for nearby flow targets and blends them as the requested flow changes. Its target moves no faster than the pump can follow.
3. Compare tracking at low and high flow. A change in settling time or overshoot shows where a single set of gains would struggle.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#146)** · [View the source code](gainpid/model.py)

[![Gain-scheduled pump control · Reference and Flow · Time (s)](../docs/motion/146.gif)](https://shonzinger-spec.github.io/ee-portfolio/#146)

**Reading the results**

Switch between Scheduled and Fixed at the same point in the reference profile. Compare the initial tracking error and the time it takes to settle after each change. Look for operating points where the scheduled gains have little effect as well as those where they change the response.

| Gains | Changes settled | Slowest | Largest overshoot | Command shake at low flow* |
|---|---|---|---|---|
| Scheduled | 6 of 6 | 1.9 s | 0.030 | 13 |
| Fixed, for middle flow | 5 of 6 | – | 0.038 | 26 |
| Fixed, for low flow | 4 of 6 | – | 0.094 | 8 |
| Fixed, for high flow | 6 of 6 | 1.0 s | 0.017 | 54 |

*Movement of the command per unit of sensor noise.

High gains are the fastest here, but make the actuator restless at low flow. Scheduling is the compromise: it settles every time without much overshoot or noise.

## Implementation

This simulated, open-source project evaluates a normalized variable-head pump plant whose actuator and flow time constants and local static gain vary with operating point. A lookup table schedules PID gains across the reference range; linear interpolation, model-based feed-forward, a filtered derivative, actuator limits, and an integral that stops at the limits are included.

```bash
python -m pip install -r requirements.txt
python -m gainpid --scenario examples/pump.json --output output/demo
python -m pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

All variables are normalized and synthetic. This is a control teaching model, not a real pump/controller design or safety case. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Overview](output/demo/overview.png)
