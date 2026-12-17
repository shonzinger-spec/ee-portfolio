# Ultrasonic infusion-line bubble demodulator

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#38)**

[![Ultrasonic bubble detection · In phase and Quadrature · Time (s)](../docs/motion/38.gif)](https://shonzinger-spec.github.io/ee-portfolio/#38)

Python simulation of a continuous-wave piezoelectric transmit/receive path, coherent I/Q demodulation, amplitude/phase features, and a robust baseline hypothesis test for bubble-like signal changes. The synthetic case inserts an attenuating, phase-shifted interval into an otherwise fluid-coupled signal.

Run:

```sh
python3 -m pytest -q
python3 -m bubble_demod --output results/detection.csv --plot results/detection.png
```

This is a simulated signal-processing example, not a medical-grade detector, infusion-pump design, validated alarm, or clinical safety claim. The simulated waveform does not represent patient data or a calibrated sensor. Read `docs/model.md` and the Opus review checklist before interpreting it.

## Simulation output

![Ultrasonic envelope and simulated bubble detection](results/detection.png)
