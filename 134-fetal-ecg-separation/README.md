# Prompt 134 — Synthetic Fetal ECG Separation

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#134)**

[![Fetal ECG separation · Synthetic fetal estimate · Time (s)](../docs/motion/134.gif)](https://shonzinger-spec.github.io/ee-portfolio/#134)

An educational signal-processing pipeline for simulated maternal abdominal ECG mixtures. It combines multi-channel whitening/symmetric FastICA to separate maternal and fetal source estimates, maternal-reference component selection, and a normalized LMS cancellation pass. It exports the synthetic source, mixed channels, separated traces, and offline QRS scoring.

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
```

The CLI writes JSON metrics, a sample-level CSV trace, and an SVG overview. A synthetic maternal reference is used both to label the ICA maternal component and to drive adaptive cancellation. The post-processing truth is only available because this is simulated data.

References: [FastICA publication](https://doi.org/10.1109/72.761722) and [Widrow et al. adaptive noise cancellation](https://doi.org/10.1109/PROC.1975.10036).

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [Opus review requirements](OPUS_REVIEW_REQUIRED.md).
