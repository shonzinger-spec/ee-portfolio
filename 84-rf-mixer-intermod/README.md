# RF Mixer Intermodulation Spurious Product Mapper

## In plain words

**Which unwanted tones could a radio mixer mistake for a useful signal?**

1. The model feeds a radio signal and a local oscillator into a mathematical approximation of a nonlinear mixer.
2. It expands their interaction into sums and differences of frequencies and combines terms that land at the same frequency.
3. The output table flags products inside the receiver’s chosen band. The worst ones land exactly on the wanted signal, because no filter can separate them.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#84)** · [View the source data](output/products.csv)

[![Mixer intermodulation · Mixer products · Frequency (MHz)](../docs/motion/84.gif)](https://shonzinger-spec.github.io/ee-portfolio/#84)

**Reading the results**

Locate the 50 MHz component and inspect its neighbors. The products table records which polynomial terms contribute to each frequency, so you can trace an unwanted component back to the part of the model that generated it.

In the default example nothing lands on the wanted signal. Run it with `--rf-ghz 3 --lo-ghz 2 --if-low-mhz 900 --if-high-mhz 1100` and two unwanted products do. They are 18.6 dB weaker than the wanted one, and the program warns about them.

[`unwanted_inputs.csv`](output/unwanted_inputs.csv) answers a second question: which other radio signals would come out at the same 50 MHz? The strongest in the radio band is the image at 2.35 GHz, which comes out exactly as strong as the wanted 2.45 GHz.

## Implementation

**(simulated, open source)** A dependency-free Python utility expands two RF/LO cosine inputs through a memoryless polynomial mixer model up to seventh order. It groups output frequencies, computes idealized peak amplitudes from user-supplied polynomial coefficients, and classifies products against a configured IF band. It also lists the other input frequencies that would reach the wanted IF. The CLI writes a CSV spur table, a CSV of unwanted inputs, JSON summary, and a spectrum SVG with an IF zoom.

Default inputs are 2.45 GHz RF at 0.02 V and 2.40 GHz LO at 0.50 V. Default polynomial coefficients and input amplitudes are synthetic, illustrative values; they are not fitted to a physical mixer. This model does not calculate real device conversion loss, filtering, noise, compression, or receiver performance.

## Simulation output

![Spectrum](output/spectrum.svg)

## Run

```sh
python3 -m rfmixer --output output
python3 -m pytest -q
bash tests/negative_gate.sh
```

The negative gate breaks twenty rules one at a time and requires a test to fail for each.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
