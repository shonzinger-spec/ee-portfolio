# Project 10 — Real-Time ECG QRS Detection (synthetic, open source)

## In plain words

**How can software count heartbeats without counting a noisy spike twice?**

1. A synthetic ECG supplies known beat times. A filter suppresses slow drift and high-frequency noise before the detector looks for steep changes.
2. Squaring and averaging the changes produces a peak around each sharp heartbeat complex. A threshold and a short waiting period limit repeat detections.
3. Match detections to the known beats. A plausible average heart rate can hide a missed beat and an extra detection that cancel each other out.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#10)** · [View the source code](main.py)

[![ECG beat detection · Synthetic ECG · Time (s)](../docs/motion/10.gif)](https://shonzinger-spec.github.io/ee-portfolio/#10)

**Reading the results**

Switch from 48 to 135 beats per minute. The peaks get closer together, leaving less time for the detector to reset. The validation script matches detections to reference beats and counts both missed beats and extra detections.

## Implementation

This Python example generates ECG-like waveforms and detects QRS complexes with a causal Pan–Tompkins-style chain: band-pass filtering, five-point derivative, squaring, moving-window integration and adaptive signal/noise thresholds. It refines each delayed energy candidate to an R-wave location using a bounded backward search. Input is synthetic; results do not describe clinical ECG performance.

## Simulation output

![Ecg detection](docs/img/ecg_detection.png)

## Run

Install `requirements.txt`, then run `python3 main.py`, `python3 -m pytest -q`, and `python3 validate.py`. The validation uses deterministic held-out seeds 5100–5119 and writes a diagnostic plot under `docs/img/`.

## Validation

On 20 generated traces at 250 Hz with varied heart rate and alternating 50/60 Hz interference, sensitivity averaged 0.9951 and positive predictive value averaged 1.0000; median absolute R-peak timing error was 0 ms. These are internal checks against the same synthetic generator's known beat times, not clinical or real-device performance estimates. Metrics are from `docs/validation.log`; unit tests: 13 passed (`docs/pytest.log`); negative gate: both mutants caught (`docs/negative_gate.log`).

The synthetic model combines Gaussian P/QRS/T components, 0.25 Hz baseline wander, mains interference, and seeded broadband/narrowband noise. The detector is causal through its filtering, integration, candidate thresholding, and backward-only timestamp refinement. Its simplified morphology and noise model do not represent patient variability, arrhythmias, electrode artifacts, or validated diagnostic use.
