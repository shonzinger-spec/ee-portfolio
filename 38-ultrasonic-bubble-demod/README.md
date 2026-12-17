# Ultrasonic infusion-line bubble demodulator

## In plain words

**Can a brief change in an ultrasonic signal reveal a bubble passing through a tube?**

1. The simulation sends a continuous tone through a modeled fluid path. A passing bubble changes the strength and timing of the received wave.
2. The receiver compares the signal with two reference waves a quarter cycle apart to recover amplitude and phase.
3. The detector compares those features with a quiet baseline. A brief departure from normal variation becomes a candidate event.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#38)** · [View the source data](results/detection.csv)

The two markers represent the in-phase and quadrature signals received across a tube.

[![Ultrasonic bubble detection · In phase and Quadrature · Time (s)](../docs/motion/38.gif)](https://shonzinger-spec.github.io/ee-portfolio/#38)

**Reading the results**

Find the interval where the in-phase signal drops, then compare the quadrature signal over that interval. The detection plot below shows how the algorithm turns the change into a score and an alarm for this synthetic example.

## Implementation

Python simulation of a continuous-wave piezoelectric transmit/receive path, coherent I/Q demodulation, amplitude/phase features, and a robust baseline hypothesis test for bubble-like signal changes. The synthetic case inserts an attenuating, phase-shifted interval into an otherwise fluid-coupled signal.

Run:

```sh
python3 -m pytest -q
python3 -m bubble_demod --output results/detection.csv --plot results/detection.png
```

This is a simulated signal-processing example, not a medical-grade detector, infusion-pump design, validated alarm, or clinical safety claim. The simulated waveform does not represent patient data or a calibrated sensor. Read `docs/model.md` and the Opus review checklist before interpreting it.

## Simulation output

![Ultrasonic envelope and simulated bubble detection](results/detection.png)
