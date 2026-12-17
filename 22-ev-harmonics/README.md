# EV fleet harmonic profiler and LC filter screen (simulated, open source)

## In plain words

**How much distortion do several EV chargers add to the supply current?**

1. The simulation combines switching currents from multiple chargers, including the offsets between their switching cycles.
2. A frequency transform separates the main supply frequency from its multiples. The program measures the current in each component.
3. Compare the individual harmonics with the total distortion. Changing switching offsets can cancel some components while leaving others almost unchanged.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#22)** · [View the source data](docs/harmonic_matrix.csv)

[![EV charging harmonics · Baseline and Filtered · Harmonic](../docs/motion/22.gif)](https://shonzinger-spec.github.io/ee-portfolio/#22)

**Reading the results**

Compare the baseline and filtered currents at the same order. The preview omits the fundamental so smaller components remain visible. The full table also reports each harmonic relative to the reference load current.

## Implementation

This project models an aggregate fleet of interleaved active-front-end chargers, synthesizes a repeatable line-current waveform, extracts harmonic RMS values with an FFT, and reports current THD, TDD, per-order current screening, and a candidate single-tuned shunt LC design. It models low-order input-current distortion and switching-frequency ripple with deterministic phase interleaving and small unit mismatch.

## Simulation output

![Harmonics](docs/harmonics.png)

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

The run writes `docs/harmonic_matrix.csv` and `docs/harmonics.png`, with captured output in `docs/run.log`. The standards interpretation and limits are described in [docs/standards_note.md](docs/standards_note.md). IEEE 519 uses TDD and per-order current limits for installation assessment at the PCC; THD is shown as a signal metric. The output is a synthetic screening result, not a compliance certification or filter construction design.

Independent Opus review is pending. See [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
