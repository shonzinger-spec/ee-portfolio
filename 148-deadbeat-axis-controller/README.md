# Saturated deadbeat motion-axis controller

## In plain words

In the ideal model, the controller can position a motion axis in two updates. The simulated drive also has a maximum acceleration and a finite set of digital command values, so some ideal requests cannot be applied exactly.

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
