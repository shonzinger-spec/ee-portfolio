# EV motor NVH harmonic current injector

## In plain words

**Can carefully timed motor current reduce a repeating vibration?**

1. The model measures torque variation against electrical angle and isolates components that repeat six and twelve times per electrical cycle.
2. It adds a compensating current with the timing and sign needed to oppose those repeating components.
3. Compare torque ripple over the same interval with compensation enabled and disabled. The result depends on how well the controller knows the motor: a small error in rotor angle removes much of the benefit.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#58)** · [View the source data](output/trace.csv)

Alternating sectors compare normalized baseline and compensated torque ripple. Rotor position is fixed.

[![Motor harmonic cancellation · Baseline and Compensated · Time (s)](../docs/motion/58.gif)](https://shonzinger-spec.github.io/ee-portfolio/#58)

**Reading the results**

Compare the positive and negative peaks before and after compensation. The acceleration plot follows the disturbance through a simplified mount model. It lets you examine whether the reduction in torque ripple carries through to simulated acceleration.

## Implementation

Prompt 58: a simulated feed-forward q-axis current injector that estimates nonlinear 6th- and 12th-electrical-order stator force/torque ripple and generates counter-current waveforms. It allows for the injected current's own effect on the force, and for the delay of the current control. The example compares torque ripple and a lumped torsional-mount vibration proxy with injection disabled and enabled.

This is a numerical demonstration using synthetic motor and mechanical parameters. Vibration reduction in the example is relative to this model only; it is not a measured acoustic result or a production FOC calibration.

| What the controller knows | Torque ripple smaller by | Vibration smaller by |
|---|---|---|
| Everything, exactly | 90% | 89% |
| Rotor angle off by 1 electrical degree | 85% | 80% |
| Rotor angle off by 2 degrees | 75% | 66% |
| Rotor angle off by 5 degrees | 43% | 22% |
| Rotor angle off by 10 degrees | 4% larger | 35% larger |
| Force 20% too large or too small | 79 to 80% | 80 to 81% |
| Current loop 30% too slow | 84% | 80% |

## Simulation output

![Harmonic cancellation](output/harmonic_cancellation.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m motornvh --out output
python3 -m pytest
./tests/negative_gate.sh
```

The negative gate breaks twenty rules one at a time and requires a test to fail for each. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
