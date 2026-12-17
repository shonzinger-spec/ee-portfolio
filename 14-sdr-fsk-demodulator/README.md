# Project 14 — 2-FSK software-defined radio receiver

## In plain words

**How does a radio recover bits when the carrier frequency and timing are slightly off?**

1. The transmitter encodes each bit as one of two tones. The simulation adds noise and offsets to the complex samples.
2. The receiver uses a known opening pattern to estimate timing and frequency offsets. For each bit it compares the corrected samples with both tones and picks the stronger match.
3. Comparing the recovered bits with the original sequence reveals when an offset moves decisions across the boundary between tones.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#14)** · [View the source code](sdr_fsk/modem.py)

[![FSK demodulation · In phase and Quadrature · Time (ms)](../docs/motion/14.gif)](https://shonzinger-spec.github.io/ee-portfolio/#14)

**Reading the results**

Reduce the signal-to-noise ratio from 20 dB to 0 dB. The two traces are the real and imaginary components of the same received signal. The sweep below shows how the receiver handles the extra noise across repeated trials.

## Implementation

This software-only demonstration generates continuous-phase binary FSK complex I/Q samples, adds seeded AWGN, carrier offset, and an integer sample-phase offset, then recovers the payload. The batch receiver acquires coarse carrier frequency and timing from the known alternating preamble, digitally downconverts with an NCO, applies matched correlators for the two FSK tones, tracks residual carrier frequency with a decision-directed second-order loop, searches the sync word, and checks payload length and a 16-bit additive checksum.

The default synthetic link uses 96 ksample/s, 1.2 ksymbol/s, 80 samples per symbol, and tones at ±2.4 kHz; bit 1 selects the positive tone. A frame contains a 16-bit alternating preamble, an 8-bit sync word, an 8-bit payload length, up to 255 payload bytes, and a 16-bit additive checksum.

## Simulation output

![FSK reception across the signal-to-noise sweep](docs/snr_sweep.png)

## Run

Use free, open-source Python, NumPy, Matplotlib, and pytest. Install dependencies with `python3 -m pip install -r requirements.txt`, then run:

```sh
python3 -m pytest -q
python3 main.py
MPLCONFIGDIR=.mplconfig python3 validate.py
```

The seeded validation used seeds 300–319 at SNR 5, 10, 15, 20, and 25 dB, with alternating positive/negative carrier offsets and all 80 integer sample phases. It recovered 100/100 synthetic packets; median end-of-frame CFO error across the five SNR summaries was 8.0 Hz. A separate 48-byte frame tracked a 2 Hz/symbol CFO ramp with 8.7 Hz end-of-frame error. Commands, tool versions, per-SNR results, and qualifications are in [`docs/verification.log`](docs/verification.log). These trials validate the generated baseband channel only; the noise, CFO values, and sample timing are synthetic, and the results do not predict hardware sensitivity or over-the-air packet error rate.

## Receiver stages

- Coarse acquisition tests each sample phase using the alternating preamble and estimates initial CFO from the expected ±deviation tones.
- A complex NCO digitally downconverts I/Q by the estimated carrier offset.
- Two complex tone correlators act as matched filters; the larger correlation energy selects the FSK bit.
- A decision-directed second-order carrier loop updates NCO frequency and phase once per symbol. The phase error is the residual frequency discriminator error integrated over one symbol; this is a 2-FSK-specific PLL detector, while the tone-energy decisions remain noncoherent.
- The receiver searches for preamble plus sync (up to two bit errors), reads the one-byte length, then checks the payload and additive checksum. Invalid or truncated packets do not return a valid payload.

Limitations: this is an offline batch receiver; the decision loop is causal after preamble acquisition, but there is no continuous stream API or clock-drift loop. Timing acquisition searches integer sample phases. The 16-bit additive checksum is not a CRC, cryptographic checksum, or high-integrity error detector. There is no RF front end, channel fading, multipath, oscillator phase noise, hardware SDR, or over-the-air measurement. The project makes no hardware sensitivity or regulatory claims. `OPUS_REVIEW_REQUIRED.md` lists independent checks that remain pending.
