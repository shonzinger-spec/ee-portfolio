# Ultrasonic infusion-line bubble demodulator

## In plain words

**Can a brief change in an ultrasonic signal reveal a bubble passing through a tube?**

1. The simulation sends a continuous tone through a modeled fluid path. A passing bubble changes the strength and timing of the received wave.
2. The receiver compares the signal with two reference waves a quarter cycle apart to recover amplitude and phase.
3. The detector compares those features with a baseline that must match a line known to be full of fluid. A change that lasts at least half a millisecond, or a missing signal, raises an alarm.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#38)** · [View the source data](results/detection.csv)

The two markers represent the in-phase and quadrature signals received across a tube.

[![Ultrasonic bubble detection · In phase and Quadrature · Time (s)](../docs/motion/38.gif)](https://shonzinger-spec.github.io/ee-portfolio/#38)

**Reading the results**

Find the interval where the in-phase signal drops, then compare the quadrature signal over that interval. The detection plot below shows how the algorithm turns the change into a score and an alarm for this synthetic example.

## Implementation

Python simulation of a continuous-wave piezoelectric transmit/receive path, coherent I/Q demodulation, amplitude/phase features, and a detector for bubble-like signal changes. The synthetic case inserts an attenuating, phase-shifted interval into an otherwise fluid-coupled signal. The bubble starts at 90.0 ms and the alarm sounds at 90.5 ms.

The alarm also covers air already in the line at start-up, a dead or missing signal, and loss that grows slowly. Interference shorter than 0.3 ms and slow drift of a few percent do not trigger it. Changes smaller than 5% in amplitude and 0.1 rad in phase are not detected.

Run:

```sh
python3 -m pytest -q
./tests/negative_gate.sh
python3 -m bubble_demod --output results/detection.csv --plot results/detection.png
```

This is a simulated signal-processing example, not a medical-grade detector, infusion-pump design, validated alarm, or clinical safety claim. The simulated waveform does not represent patient data or a calibrated sensor. Read `docs/model.md` and the [review record](OPUS_REVIEW_REQUIRED.md) before interpreting it.

## Simulation output

![Ultrasonic envelope and simulated bubble detection](results/detection.png)
