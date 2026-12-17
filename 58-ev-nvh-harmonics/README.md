# EV motor NVH harmonic current injector

## In plain words

**Can carefully timed motor current reduce a repeating vibration?**

1. The model measures torque variation against electrical angle and isolates components that repeat six and twelve times per electrical cycle.
2. It adds a compensating current with the timing and sign needed to oppose those repeating components.
3. Compare torque ripple over the same interval with compensation enabled and disabled. A smaller oscillation means a smoother simulated drive.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#58)** · [View the source data](output/trace.csv)

Alternating sectors compare normalized baseline and compensated torque ripple. Rotor position is fixed.

[![Motor harmonic cancellation · Baseline and Compensated · Time (s)](../docs/motion/58.gif)](https://shonzinger-spec.github.io/ee-portfolio/#58)

**Reading the results**

Compare the positive and negative peaks before and after compensation. The acceleration plot follows the disturbance through a simplified mount model. It lets you examine whether the reduction in torque ripple carries through to simulated acceleration.

## Implementation

Prompt 58: a simulated feed-forward q-axis current injector that estimates nonlinear 6th- and 12th-electrical-order stator force/torque ripple and generates counter-current waveforms. The example compares torque ripple and a lumped torsional-mount vibration proxy with injection disabled and enabled.

This is a numerical demonstration using synthetic motor and mechanical parameters. Vibration reduction in the example is relative to this model only; it is not a measured acoustic result or a production FOC calibration.

## Simulation output

![Harmonic cancellation](output/harmonic_cancellation.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m motornvh --out output
python3 -m pytest
./tests/negative_gate.sh
```

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and the [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
