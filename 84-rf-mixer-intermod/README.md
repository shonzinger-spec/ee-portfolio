# RF Mixer Intermodulation Spurious Product Mapper

## In plain words

**Which unwanted tones could a radio mixer mistake for a useful signal?**

1. The model feeds a radio signal and a local oscillator into a mathematical approximation of a nonlinear mixer.
2. It expands their interaction into sums and differences of frequencies and combines terms that land at the same frequency.
3. The output table flags products inside the receiver’s chosen band. A weak unwanted tone there is harder to filter out than a strong one far away.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#84)** · [View the source data](output/products.csv)

[![Mixer intermodulation · Mixer products · Frequency (MHz)](../docs/motion/84.gif)](https://shonzinger-spec.github.io/ee-portfolio/#84)

**Reading the results**

Locate the 50 MHz component and inspect its neighbors. The products table records which polynomial terms contribute to each frequency, so you can trace an unwanted component back to the part of the model that generated it.

## Implementation

**(simulated, open source)** A dependency-free Python utility expands two RF/LO cosine inputs through a memoryless polynomial mixer model up to seventh order. It groups output frequencies, computes idealized peak amplitudes from user-supplied polynomial coefficients, and classifies products against a configured IF band. The CLI writes a CSV spur table, JSON summary, and a spectrum SVG with an IF zoom.

Default inputs are 2.45 GHz RF and 2.40 GHz LO. Default polynomial coefficients and input amplitudes are synthetic, illustrative values; they are not fitted to a physical mixer. This model does not calculate real device conversion loss, filtering, noise, compression, or receiver performance.

## Simulation output

![Spectrum](output/spectrum.svg)

## Run

```sh
python3 -m rfmixer --output output
python3 -m pytest -q
```

See [model notes and references](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
