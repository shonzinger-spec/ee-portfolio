# 134 — Synthetic Fetal ECG Separation

## In plain words

**Can a weak heartbeat be separated from a stronger rhythm recorded by the same sensors?**

1. The generator mixes two known heart rhythms into several synthetic channels in different proportions.
2. The algorithm filters out slow drift and noise, looks for components that vary independently, and uses a reference to tell the maternal one from the other.
3. Compare the recovered peaks with the original simulated sources. Suppressing the stronger signal is useful only if the weaker beats survive, so the result is reported only when it repeats like a heartbeat.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#134)** · [View the source code](fetal_ecg/model.py)

[![Fetal ECG separation · Synthetic fetal estimate · Time (s)](../docs/motion/134.gif)](https://shonzinger-spec.github.io/ee-portfolio/#134)

**Reading the results**

Switch between strong maternal interference and the noisier mixture. Compare the recovered waveform with the known synthetic source in the project output. In the noisier mixture some beats are visible, but the pipeline reports `NO_RELIABLE_FETAL_BEAT` and gives no rate.

## Implementation

An educational signal-processing pipeline for simulated maternal abdominal ECG mixtures. It combines an 8–30 Hz zero-phase filter, multi-channel whitening and symmetric FastICA, maternal-reference component selection, and a normalized LMS pass that runs only if maternal signal is left over. A regularity score decides whether there is a heartbeat to report.

| Scenario | Status | Rate (true) | Beats found, F1 |
|---|---|---|---|
| High maternal crosstalk | `OK` | 140 bpm (140) | 1.00 |
| Lower fetal amplitude, more noise | `NO_RELIABLE_FETAL_BEAT` | none (145) | 0.54 |
| No fetal signal, 40 random records | `NO_RELIABLE_FETAL_BEAT` | none | |

It exports the synthetic source, mixed channels, separated traces, and offline QRS scoring.

> **Not a clinical monitor.** This project uses generated ECG-like signals and known synthetic ground truth. It is not validated on patient data, cannot identify fetal heart conditions, and must not be used for diagnosis or care.

## Simulation output

![Synthetic ECG separation with channel crosstalk](output/crosstalk/separation_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m fetal_ecg --scenario examples/high_maternal_crosstalk.json --output output
python -m unittest discover -s tests -v
./tests/negative_gate.sh
```

The CLI writes JSON metrics, a sample-level CSV trace, and an SVG overview. A synthetic maternal reference labels the ICA maternal component and drives the adaptive filter when it is used. Without a usable reference the status is `NO_MATERNAL_REFERENCE`. The post-processing truth is only available because this is simulated data.

References: [FastICA publication](https://doi.org/10.1109/72.761722) and [Widrow et al. adaptive noise cancellation](https://doi.org/10.1109/PROC.1975.10036).

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md).
