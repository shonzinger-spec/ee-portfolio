# 64x8 multi-user MIMO precoding simulation

## In plain words

**How can one antenna array send different messages to eight receivers at once?**

1. The simulation describes how a signal from each of 64 antennas reaches each receiver.
2. One method chooses antenna weights to cancel interference. The other balances cancellation against the effect of noise. Both use the same total transmit power.
3. Compare how much information the users receive per unit of bandwidth as noise changes. Check individual users too, since a high total can hide a weak connection.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#212)** · [View the source code](main.py)

[![Multi-user MIMO precoding · ZF and MMSE · SNR(dB)](../docs/motion/212.gif)](https://shonzinger-spec.github.io/ee-portfolio/#212)

**Reading the results**

Follow the two spectral-efficiency curves as the signal-to-noise ratio changes. The per-user plot below provides a second view. A high total rate can coexist with uneven performance across receivers.

## Implementation

A reproducible narrowband downlink example compares zero-forcing (ZF) and regularized minimum mean-square error (MMSE) precoding for a 64-element half-wavelength ULA serving eight single-antenna users. Both methods use the same channel and are normalized to the same total transmit-power budget.

## Simulation output

![Mimo results](artifacts/mimo_results.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 main.py --output-dir artifacts
```

The command writes `snr_sweep.csv`, `per_user_sinr.csv`, `summary.json`, and `mimo_results.svg`. Use `--snr-db -5 0 10 20`, `--seed`, and `--symbols` to customize the run.

## Model

The channel matrix `H` has shape users-by-antennas. Each user row combines a ULA steering vector at the configured azimuth with independent diffuse complex Gaussian scatter under a Rician-like K-factor; each row is normalized to unit norm. It is a seeded, flat-fading abstraction rather than a 3GPP channel model.

ZF uses `W0 = Hᴴ (H Hᴴ)⁻¹`. MMSE uses `W0 = Hᴴ (H Hᴴ + α I)⁻¹`, with `α = K σ² / Ptotal`. Each raw matrix is scaled so `||W||F² = Ptotal`. Unit-variance independent complex Gaussian user symbols are transmitted. For effective channel `G = H W`, analytical per-user SINR is `|Gkk|² / (Σj≠k |Gkj|² + σ²)` and sum spectral efficiency is `Σk log₂(1+SINRk)`. A seeded finite-symbol link run separately estimates SINR for a numerical cross-check.

## Limits

This model omits OFDM, coding, scheduling, mobility, channel estimation error, frequency selectivity, RF-chain impairments, user-side antenna arrays, power amplifier nonlinearities, and standardized 5G test procedures. The reported rate is a Shannon-style uncoded analytical estimate for this synthetic channel, not measured throughput or commercial 5G performance. It does not prove either precoder globally optimal or suitable for deployment.
