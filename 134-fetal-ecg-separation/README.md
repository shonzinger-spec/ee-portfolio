# 134 — Synthetic Fetal ECG Separation

## In plain words

**Can a weak heartbeat be separated from a stronger rhythm recorded by the same sensors?**

1. The generator mixes two known heart rhythms into several synthetic channels in different proportions.
2. The algorithm looks for components that vary independently, identifies the dominant maternal rhythm using a reference and reduces its remaining contribution with an adaptive filter.
3. Compare the recovered peaks with the original simulated sources. Suppressing the stronger signal is useful only if the weaker beats survive.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#134)** · [View the source code](fetal_ecg/model.py)

[![Fetal ECG separation · Synthetic fetal estimate · Time (s)](../docs/motion/134.gif)](https://shonzinger-spec.github.io/ee-portfolio/#134)

**Reading the results**

Switch between strong maternal interference and the noisier mixture. Compare the recovered waveform with the known synthetic source in the project output. The timing comparison can expose missed peaks even when the overall shape looks plausible.

## Implementation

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
