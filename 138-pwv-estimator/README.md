# 138 — Synthetic Pulse Transit-Time Estimator

## In plain words

**How can two pulse recordings reveal how fast a wave traveled?**

1. The generator creates synchronized signals at two virtual measurement sites separated by a known distance.
2. The estimator measures the beat rate, finds the start of each rising edge and matches corresponding beats to get the travel delay.
3. Divide the path length by the mean delay to estimate speed. A small timing error matters more when the two arrivals are close together.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#138)** · [View the source data](output/)

[![Pulse wave velocity · Proximal and Distal · Time (s)](../docs/motion/138.gif)](https://shonzinger-spec.github.io/ee-portfolio/#138)

**Reading the results**

Compare the low-noise and noisy cases around the leading edge of the same pulse. A small shift in the detected crossing changes the inferred delay. Matching the wrong pair of pulses produces a much larger timing error.

## Implementation

An educational DSP pipeline for synchronized synthetic proximal carotid and distal femoral PPG-like waveforms. It measures the beat period, detects pulse peaks, works back to each rising foot, refines the crossing with cubic interpolation, matches pulses, and reports a synthetic pulse transit time (PTT) and path-length/mean-PTT ratio.

> **Not a diagnostic tool.** Signals, path length, transit delay, and noise are generated fixtures. This is not validated on people or clinical sensors, and its velocity output must not be used for diagnosis or care.

## Accuracy

| Case (100 new random records each) | Typical timing error | Worst | Beats matched of 24 |
|---|---|---|---|
| Low noise | 3.8 ms | 4.3 ms | 23 to 24 |
| Noisy | 5.2 ms | 7.1 ms | 17 to 24 |

Timing error is RMS over the matched beats of a record. About 4 ms of it is a constant delay caused by the different pulse shapes. The cubic interpolation improves on a straight line by only about 0.01 ms. Heart rates from 30 to 150 beats per minute are supported.

## Simulation output

![Pulse timing in the low-noise case](output/low_noise/wave_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m pwv --scenario examples/low_noise.json --output output/low_noise
python -m pwv --scenario examples/noisy_synchronized.json --output output/noisy
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

The CLI exports summary JSON, sample trace CSV, and SVG waveforms with detected feet. See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md).
