# Saturated deadbeat motion-axis controller

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#148)**

[![Deadbeat positioning · Reference and Position · Time (s)](../docs/motion/148.gif)](https://shonzinger-spec.github.io/ee-portfolio/#148)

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
