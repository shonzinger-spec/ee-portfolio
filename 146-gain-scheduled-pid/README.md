# Gain-scheduled PID pump simulation

## In plain words

**Why does a pump respond well at one flow rate and poorly at another?**

1. The pump model changes its sensitivity and response time with the operating point.
2. The controller looks up feedback settings for nearby flow targets and blends them as the requested flow changes. It also accounts for the actuator reaching its limits.
3. Compare tracking at low and high flow. A change in settling time or overshoot shows where a single set of gains would struggle.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#146)** · [View the source code](gainpid/model.py)

[![Gain-scheduled pump control · Reference and Flow · Time (s)](../docs/motion/146.gif)](https://shonzinger-spec.github.io/ee-portfolio/#146)

**Reading the results**

Switch between Scheduled and Fixed at the same point in the reference profile. Compare the initial tracking error and the time it takes to settle after each change. Look for operating points where the scheduled gains have little effect as well as those where they change the response.

## Implementation

This simulated, open-source project evaluates a normalized variable-head pump plant whose actuator and flow time constants and local static gain vary with operating point. A lookup table schedules PID gains across the reference range; linear interpolation, feed-forward, filtered derivative-on-measurement, actuator saturation, and anti-windup are included.

```bash
python -m pip install -r requirements.txt
python -m gainpid --scenario examples/pump.json --output output/demo
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

All variables are normalized and synthetic. This is a control teaching model, not a real pump/controller design or safety case. See [model notes](docs/model.md), [verification results](docs/verification.log), and [Opus review instructions](OPUS_REVIEW_REQUIRED.md).

## Simulation output

![Overview](output/demo/overview.svg)
