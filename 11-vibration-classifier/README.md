# Project 11 — Edge vibration fault classifier (synthetic, open source)

## In plain words

**Can a vibration recording distinguish an unbalanced rotor from repeated impacts?**

1. The generator creates short three-axis recordings for several machine conditions, with a known label for each window.
2. The classifier measures the vibration at one and two times shaft speed, then looks for impacts that repeat at a steady rate.
3. A repeating imbalance concentrates energy near the rotation rate. Brief impacts spread it over more frequencies. The test checks these deliberately distinct synthetic patterns.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#11)** · [View the source code](vibration/synth.py)

[![Vibration fault classification · X axis and Y axis · Time (s)](../docs/motion/11.gif)](https://shonzinger-spec.github.io/ee-portfolio/#11)

**Reading the results**

Compare imbalance with the outer-race fault. Look for a repeating oscillation in one case and short bursts in the other. The confusion matrices below show which categories the classifier mixes up across the synthetic examples.

## Implementation

This project generates three-axis accelerometer windows for four deliberately distinct synthetic signatures: normal operation, rotating imbalance, impulsive outer-race damage, and misalignment. The classifier is a short list of rules and needs the shaft speed:

1. A silent axis gives `unknown`.
2. A strong line at 2.5 to 10 times shaft speed in the envelope of the signal above 200 Hz means repeated impacts, reported as `outer_race_fault`. This works for any resonance in that range.
3. A tone of at least 0.25 m/s² at shaft speed means `imbalance`; at twice shaft speed, `misalignment`. The larger one is reported.
4. A tone that strong at another frequency gives `unknown`. Everything else is `normal`.

RMS, kurtosis and crest factor are reported for reference and do not affect the decision. This is a DSP demonstration, not a trained model or a field-validated predictive-maintenance system.

Run `python3 -m pytest -q`, `python3 main.py`, and `python3 validate.py`. The study uses seeds 3000–3019, which were not used to choose the limits, at six noise levels, totaling 480 synthetic windows. Every window was classified correctly up to a noise standard deviation of 0.35 m/s². At 0.50 m/s² only 5 % of the bearing faults were found and at 0.80 m/s² none were; the misses were reported as `normal`. No normal window was flagged at any level. These results reflect intentionally separated signal templates rather than real-world generalization. Numbers come from `docs/validation.log`; unit tests are in `docs/pytest.log` and the eight-mutant check in `docs/negative_gate.log`.

The generated signals use fixed template tones and an amplitude-modulated high-frequency impact train. One label is returned per window, so a second simultaneous fault is not reported. Impacts are not tied to a bearing geometry: any repeated impact in the searched range is labelled as an outer-race fault. No real accelerometer data, bearing measurements, trained neural-network weights, or hardware are included, and the limits are not machine severity limits.

## Simulation output

![Confusion matrices](docs/confusion_matrices.png)
