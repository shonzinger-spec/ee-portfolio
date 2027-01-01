# SDR Power Amplifier Digital Predistortion Linearizer

## In plain words

**Can intentionally distorting a signal make an amplifier’s output cleaner?**

1. A simulated amplifier changes the signal according to its present and recent samples. The program records what went in and what came out.
2. It fits a correction that bends the input in the opposite direction before amplification.
3. The correction is tested on a separate generated waveform. Compare energy leaking into neighboring frequencies to see whether the improvement carries over, and how it fades when the signal is too large for the amplifier.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#88)** · [View the source data](output/adaptation_history.csv)

[![Amplifier predistortion · Training ACLR · Iteration](../docs/motion/88.gif)](https://shonzinger-spec.github.io/ee-portfolio/#88)

**Reading the results**

The preview shows leakage during fitting. Nearly all of the improvement comes in the first round. To judge whether the correction transfers, compare the spectrum below, which comes from a signal that was not used for fitting. Leakage falls from −38.5 to −64.3 dB.

The table shows how far that holds. Each row is the middle result of 25 random signals, from [`output/robustness.csv`](output/robustness.csv).

| Case | Leakage before | After | Smallest improvement |
|---|---|---|---|
| Signal level 0.20 | −42.2 dB | −72.5 dB | 29.1 dB |
| **Signal level 0.25 (example)** | −38.5 dB | −65.0 dB | 20.5 dB |
| Signal level 0.30 | −35.7 dB | −52.6 dB | 10.4 dB |
| Signal level 0.40 | −31.4 dB | −36.5 dB | 3.5 dB |
| Noisy measuring receiver (20 dB) | −38.5 dB | −57.8 dB | 15.3 dB |
| Different kind of amplifier | −38.6 dB | −64.7 dB | 19.5 dB |
| Amplifier changed by 5% after fitting | −37.6 dB | −55.3 dB | 15.4 dB |

The amplifier gives no more output once its input reaches 1.0. At higher signal levels the peaks go past that, and no correction can restore them.

## Implementation

**(simulated, open source)** A Python/NumPy OFDM baseband exercise with a synthetic memory-polynomial power amplifier and batch indirect-learning digital predistortion. Coefficients are fitted on one seeded waveform over several rounds, and the round with the least leakage is kept. It is then evaluated on a separate waveform. It emits adaptation and IQ/spectrum CSVs, a JSON report, and AM-AM/AM-PM, ACLR, and spectrum plots.

The model is not fitted to a specific PA. ACLR uses educational adjacent-channel masks, and DPD raises the peaks of the signal sent to the amplifier. The PA is a polynomial up to an input of 1.0 and flat above it. No RF hardware, DAC/ADC, standard compliance, or regulatory performance is claimed.

## Simulation output

![Aclr comparison](output/aclr_comparison.png)

![Pa characteristics](output/pa_characteristics.png)

![Spectrum](output/spectrum.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m dpd --output output
python3 -m pytest -q
bash tests/negative_gate.sh
```

`--drive-rms` changes the signal level. The negative gate breaks twenty-two rules one at a time and requires a test to fail for each.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
