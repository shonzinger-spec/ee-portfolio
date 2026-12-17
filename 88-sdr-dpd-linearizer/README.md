# SDR Power Amplifier Digital Predistortion Linearizer (Prompt 88)

## In plain words

A power amplifier can distort a transmitted signal and spread energy into adjacent channels. This project learns a correction to apply before amplification, then evaluates the corrected amplifier on a separate synthetic waveform.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#88)** · [View the source data](output/adaptation_history.csv)

[![Amplifier predistortion · Training ACLR · Iteration](../docs/motion/88.gif)](https://shonzinger-spec.github.io/ee-portfolio/#88)

**Reading the results**

The preview shows the training objective as the coefficients change. To judge whether the correction transfers, compare the held-out spectrum and adjacent-channel measurements below. Also check the higher peak-to-average power ratio required at the input.

## Implementation

**(simulated, open source)** A Python/NumPy OFDM baseband exercise with a synthetic memory-polynomial power amplifier and batch indirect-learning digital predistortion. Coefficients are fit on one seeded waveform, accepted only when the training leakage objective improves, then evaluated on a separate synthetic waveform. It emits adaptation and IQ/spectrum CSVs, a JSON report, and AM-AM/AM-PM, ACLR, and spectrum plots.

The model is not fitted to a specific PA. ACLR uses educational baseband adjacent-channel masks, and DPD raises waveform PAPR; exact held-out metrics are recorded in `docs/verification.log`. No RF hardware, DAC/ADC, standard compliance, or regulatory performance is claimed.

## Simulation output

![Aclr comparison](output/aclr_comparison.png)

![Pa characteristics](output/pa_characteristics.png)

![Spectrum](output/spectrum.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m dpd --output output
python3 -m pytest -q
```

See [model notes and sources](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
