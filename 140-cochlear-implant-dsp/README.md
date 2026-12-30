# Cochlear implant DSP teaching prototype

## In plain words

**How can a processor represent a changing sound using only a few active channels?**

1. The processor splits a sound recording into short windows and calculates which frequencies are present in each one.
2. The program measures the strength of the sound in each frequency band, ignores bands that hold only faint noise, selects the strongest and compresses their levels into a smaller range.
3. The output schedules separate channel events without overlap. Watch the tones grow and fade to see when the selected channels change. The events are abstract software outputs.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#140)** · [View the source data](output/two_tone/envelopes.csv)

[![Cochlear implant filter bank · Band 1 and Band 2 · Time (s)](../docs/motion/140.gif)](https://shonzinger-spec.github.io/ee-portfolio/#140)

**Reading the results**

The preview follows two bands of a synthetic three-tone input. Compare their peaks with the event table to see how a continuous envelope becomes discrete channel activity. These are abstract software events with no hardware stimulation interface.

## Implementation

This project demonstrates a small, fully synthetic audio-to-channel-event pipeline. It frames mono audio, computes a short-time spectrum, extracts the RMS envelope of each band, selects up to N of the strongest of M bands, compresses their levels, and schedules abstract, non-overlapping channel events.

The output is **not an implant control signal**. It contains no electrode current, charge, pulse width, clinical mapping, telemetry, or hardware interface. It is not intended for hearing assessment, treatment, or use by an implant user. The simulator does not establish speech intelligibility or clinical benefit.

## Simulation output

![Overview](output/two_tone/overview.svg)

## Run

Requires Python 3.10+ and NumPy. From this directory:

```bash
python -m pip install -r requirements.txt
python -m ci_dsp --scenario examples/two_tone.json --output output/two_tone
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

The CLI writes `summary.json`, `envelopes.csv`, `events.csv`, and an SVG overview. The example audio is generated from modulated tones and noise; no speech or patient recording is included.

See [the model notes](docs/model.md), [the test plan](docs/test-plan.md), and [the verification record](docs/verification.log). Findings are in the [review record](OPUS_REVIEW_REQUIRED.md).
