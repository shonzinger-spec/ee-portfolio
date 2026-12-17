# Saturated deadbeat motion-axis controller

## In plain words

**Can a motorized axis reach a new position in just two controller updates?**

1. The ideal model uses the current position and velocity to calculate an acceleration that moves the axis toward its target.
2. The next command removes the remaining velocity. The simulated hardware then repeats the exercise with discrete command levels and an acceleration limit.
3. Compare the ideal two-update response with the limited one. If the requested acceleration is unavailable, the mathematical guarantee no longer applies.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#148)** · [View the source data](output/demo/axis_trace.csv)

Compare the commanded and actual position along two parallel slides.

[![Deadbeat positioning · Reference and Position · Time (s)](../docs/motion/148.gif)](https://shonzinger-spec.github.io/ee-portfolio/#148)

**Reading the results**

Compare the requested position with the actual trajectory. Where they separate, inspect the raw and applied acceleration columns. They show whether a motion limit clipped the request before the digital output was generated.

## Implementation

A simulated, open-source discrete double-integrator motion axis with a pole-at-zero state-feedback law, signed integer DAC output, strict acceleration saturation, and trace export. The ideal unsaturated linear model has a nilpotent closed-loop transition, so constant position steps are reached in two updates. DAC quantization and actuator bounds alter that ideal response; saturated moves are measured separately.

```bash
python -m pip install -r requirements.txt
python -m deadbeat --scenario examples/axis.json --output output/demo
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

All axis values are synthetic. See [model notes](docs/model.md), [verification record](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md). This simulation is not a machine controller or motion-safety certification.

## Simulation output

![Overview](output/demo/overview.svg)
