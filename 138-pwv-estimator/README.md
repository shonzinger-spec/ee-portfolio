# Prompt 138 — Synthetic Pulse Transit-Time Estimator

## In plain words

The simulator creates two pulse waveforms separated by a known travel time. The estimator finds corresponding rising edges, refines their timing between samples and uses the path length to calculate a velocity estimate.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#138)** · [View the source data](output/)

[![Pulse wave velocity · Proximal and Distal · Time (s)](../docs/motion/138.gif)](https://shonzinger-spec.github.io/ee-portfolio/#138)

**Reading the results**

Compare the low-noise and noisy cases around the leading edge of the same pulse. A small shift in the detected crossing changes the inferred delay. Matching the wrong pair of pulses produces a much larger timing error.

## Implementation

An educational DSP pipeline for synchronized synthetic proximal carotid and distal femoral PPG-like waveforms. It detects pulse peaks and rising-foot crossings, refines each threshold crossing with cubic upsampling and zero-crossing interpolation, matches pulses, and reports a synthetic pulse transit time (PTT) and path-length/mean-PTT ratio.

> **Not a diagnostic tool.** Signals, path length, transit delay, and noise are generated fixtures. This is not validated on people or clinical sensors, and its velocity output must not be used for diagnosis or care.

## Simulation output

![Pulse timing in the low-noise case](output/low_noise/wave_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m pwv --scenario examples/noisy_synchronized.json --output output
python -m unittest discover -s tests -v
```

The CLI exports summary JSON, sample trace CSV, and SVG waveforms with detected feet. See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
