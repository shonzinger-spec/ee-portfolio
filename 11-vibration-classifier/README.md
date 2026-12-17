# Project 11 — Edge vibration fault classifier (synthetic, open source)

## In plain words

**Can a vibration recording distinguish an unbalanced rotor from repeated impacts?**

1. The generator creates short three-axis recordings for several machine conditions, with a known label for each window.
2. The classifier compares features of the vibration, including how energy is distributed across frequencies and how sharply the signal peaks.
3. A repeating imbalance concentrates energy near the rotation rate. Brief impacts spread it over more frequencies. The test checks these deliberately distinct synthetic patterns.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#11)** · [View the source code](vibration/synth.py)

[![Vibration fault classification · X axis and Y axis · Time (s)](../docs/motion/11.gif)](https://shonzinger-spec.github.io/ee-portfolio/#11)

**Reading the results**

Compare imbalance with the outer-race fault. Look for a repeating oscillation in one case and short bursts in the other. The confusion matrices below show which categories the classifier mixes up across the synthetic examples.

## Implementation

This project generates three-axis accelerometer windows for four deliberately distinct synthetic signatures: normal operation, rotating imbalance, impulsive outer-race damage, and misalignment. It extracts RMS, kurtosis, crest factor, and dominant spectral frequencies, then applies a transparent fixed-point rule classifier. It is a DSP demonstration; it is not a trained model or a field-validated predictive-maintenance system.

Run `python3 -m pytest -q`, `python3 main.py`, and `python3 validate.py`. The held-out study uses seeds 900–919 at three injected noise levels (0.05, 0.12, 0.20 m/s²), totaling 240 synthetic windows. Accuracy was 1.000 at each level, reflecting the intentionally separated signal templates rather than real-world generalization. Numbers come from `docs/validation.log`; unit tests are in `docs/pytest.log` and the mutant check in `docs/negative_gate.log`. The confusion plot is `docs/confusion_matrices.png`.

The generated signals use fixed template tones and an amplitude-modulated high-frequency impact train. The spectral lines are intentionally distinguishable. No real accelerometer data, bearing measurements, trained neural-network weights, or hardware are included. An independent review must challenge class overlap and assumptions before any hiring or predictive-maintenance claim is made.

## Simulation output

![Confusion matrices](docs/confusion_matrices.png)
