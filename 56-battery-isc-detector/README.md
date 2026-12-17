# Multi-cell battery internal-short precursor detector

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#56)**

[![Battery internal short detection · Estimated and True resistance · Time (h)](../docs/motion/56.gif)](https://shonzinger-spec.github.io/ee-portfolio/#56)

Prompt 56: a synthetic telemetry pipeline for tracking per-cell capacity and self-discharge conductance with an augmented-state Extended Kalman Filter (EKF), then flagging sustained structural deviations. It includes voltage, pack-current, and temperature signals from a configurable multi-cell simulation, per-cell estimates, anomaly alerts, CSV output, and plots.

This is a software experiment with synthetic data. An alert means only that the simulated cell deviates under the model assumptions. It is not a validated internal-short detector, a prediction of thermal runaway, or a battery safety system.

## Simulation output

![Isc estimate](output/isc_estimate.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m battery_isc --out output
python3 -m pytest
./tests/negative_gate.sh
```

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and the [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
