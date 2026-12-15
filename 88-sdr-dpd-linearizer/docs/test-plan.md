# Acceptance checks

- Seeded OFDM generation is repeatable, normalized to the configured RMS, and distinct across seeds.
- The PA exhibits configured amplitude/phase behavior and delayed memory terms.
- Complex least-squares postdistortion reduces error on the training capture.
- The adaptive loop accepts only training-ACLR-improving updates and rejects a regression.
- On an independently seeded held-out OFDM waveform, DPD materially lowers worst adjacent/channel leakage and improves gain-calibrated EVM; its PAPR increase is reported.
- CLI writes summary, adaptation history, held-out IQ/spectrum CSVs, and AM-AM/AM-PM, ACLR, and spectrum figures.
- An isolated DPD-bypass mutant must fail the held-out ACLR/EVM acceptance gate.
