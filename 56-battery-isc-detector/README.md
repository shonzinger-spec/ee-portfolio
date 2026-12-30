# Multi-cell battery internal-short precursor detector

## In plain words

**Can battery measurements reveal a cell that slowly discharges itself?**

1. The simulation creates pack current, cell voltages and temperatures while changing the leakage path inside a cell.
2. A filter predicts each voltage and uses the difference from the simulated measurement to revise its estimates of capacity and leakage.
3. Voltage loss that charge use cannot explain, together with a rising leak estimate, triggers a flag. A failed voltage sensor is reported separately. Compare the estimated leakage resistance with the hidden value used by the generator to see how long detection takes.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#56)** · [View the source code](battery_isc/__main__.py)

The columns compare estimated and true resistance over the recorded range.

[![Battery internal short detection · Estimated and True resistance · Time (h)](../docs/motion/56.gif)](https://shonzinger-spec.github.io/ee-portfolio/#56)

**Reading the results**

The simulator records the planted resistance as well as the estimate. Compare the curves around the fault onset. A delay between them shows how much evidence the filter needs before the new condition becomes visible in its estimate. In this run the alarm comes 2.1 hours after the short.

## Implementation

Prompt 56: a synthetic telemetry pipeline for tracking per-cell capacity and self-discharge conductance with an augmented-state Extended Kalman Filter (EKF), then flagging sustained structural deviations. It includes voltage, pack-current, and temperature signals from a configurable multi-cell simulation, per-cell estimates, anomaly alerts, CSV output, and plots.

This is a software experiment with synthetic data. An alert means only that the simulated cell deviates under the model assumptions. It is not a validated internal-short detector, a prediction of thermal runaway, or a battery safety system.

## How long detection takes

One run is one battery. `scripts/seed_study.py` repeats it with different random cells and noise, over a 36-hour record with the short starting at 18 hours:

| Short | Batteries | Found | Delay |
|---|---|---|---|
| 20 Ω | 8 | 8 | 0.6–0.8 h |
| 80 Ω | 24 | 24 | 2.0–3.0 h |
| 80 Ω, starting at 2 h | 8 | 8 | 2.1–3.1 h |
| 320 Ω | 8 | 8 | 14.2–17.0 h |
| 640 to 1900 Ω | 24 | 0 | not within 18 h |
| None | 24 | no false alarms | |

## Simulation output

![Isc estimate](output/isc_estimate.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m battery_isc --out output
python3 -m pytest
./tests/negative_gate.sh
PYTHONPATH=. python3 scripts/seed_study.py
```

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and the [review record](OPUS_REVIEW_REQUIRED.md).
