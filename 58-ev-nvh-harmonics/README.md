# EV motor NVH harmonic current injector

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
