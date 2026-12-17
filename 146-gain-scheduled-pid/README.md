# Gain-scheduled PID pump simulation

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#146)**

[![Gain-scheduled pump control · Reference and Flow · Time (s)](../docs/motion/146.gif)](https://shonzinger-spec.github.io/ee-portfolio/#146)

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
