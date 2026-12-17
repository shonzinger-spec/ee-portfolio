# Fixed-Point 3-Band Audio Equalizer

## In plain words

**Can a small processor adjust bass, mids and treble using only integer math?**

1. The equalizer sends each audio sample through three filters in sequence. Each filter keeps a small history of earlier values.
2. It uses wider intermediate sums, rounds the result and limits values that would exceed the output range.
3. Compare frequency response and clipping as gain rises. A filter can produce the desired boost for quiet audio while running out of range on loud peaks.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#221)** · [View the source data](docs/response.csv)

[![Fixed-point audio equalizer · Input energy and Output energy · Frequency(Hz)](../docs/motion/221.gif)](https://shonzinger-spec.github.io/ee-portfolio/#221)

**Reading the results**

Compare input and output energy at the same test frequency. The ratio indicates which parts of the spectrum the equalizer boosts or cuts. The saturation counter helps distinguish the intended filter response from clipping.

## Implementation

A portable C11 model of a three-section audio equalizer: bass low shelf, mid peaking EQ, and treble high shelf. The DSP implementation uses signed Q1.15 samples, signed Q3.13 normalized biquad coefficients, widened integer accumulators, explicit rounding, and saturation. No floating-point types or floating-point library calls appear in `src/` or `tests/`.

## Simulation output

![Response](docs/response.png)

## Build and run

```sh
make test
make demo
```

`make demo` writes `docs/response.csv` from a deterministic fixed-point tone sweep and renders `docs/response.png`. `make validate` runs both the host suite and the demo. The optional plotting step uses Python 3 with Matplotlib; coefficient design and sample processing remain in C integer arithmetic. `make clean` removes generated build and sweep artifacts.

## Default setup

- Sample rate: 48 kHz
- Bass: +6 dB low shelf, 500 Hz corner
- Mid: -3 dB peaking, 1 kHz center, Q=1.000
- Treble: +4 dB high shelf, 8 kHz corner
- Gain controls: -12 to +12 dB in 0.5 dB steps
- Q control: 0.500 to 10.000

The low-shelf corner is deliberately no lower than `floor(sample_rate/96)` (and at least 20 Hz) so Q3.13 denominator coefficients retain enough resolution. This makes the 48 kHz minimum 500 Hz. It is a numeric constraint of this coefficient format and is exposed in input validation.

## Fixed-point design

The coefficient designer evaluates RBJ cookbook peaking and S=1 shelving equations with fixed-point CORDIC trigonometry and a pre-rounded gain table. A coefficient set is accepted only if each coefficient fits Q3.13 and the quantized second-order denominator passes strict Jury stability inequalities. Initialization is transactional: if any band is invalid, the active equalizer object remains unchanged.

Each sample multiply accumulates in `int64_t`; symmetric round-to-nearest is applied before conversion back to Q1.15. Values outside `[-32768, 32767]` saturate, and each filter section counts saturation events. The cascade runs bass, mid, then treble.

## Verification evidence

The C host suite checks CORDIC cardinal points, all three coefficient families, zero-gain identity, boost and cut response, out-of-band behavior, invalid parameter rejection, maximum-gain full-scale saturation, counter consistency, and transactional initialization. The recorded command output is in `docs/verification.log`. The sweep CSV and response plot are synthetic calculations, not measured audio or hardware data.

## Limits

This is a fixed-point algorithm demonstration. It has no audio-device or MCU integration, execution-time benchmark, target-specific overflow proof, real-time guarantee, subjective listening test, or hardware validation. Coefficient equations are referenced in [`docs/references.md`](docs/references.md). Independent review is required; see [`OPUS_REVIEW_REQUIRED.md`](OPUS_REVIEW_REQUIRED.md).
