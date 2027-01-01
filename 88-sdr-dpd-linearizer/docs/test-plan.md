# Acceptance checks

- Seeded OFDM generation is repeatable, normalized to the configured RMS, and distinct across seeds.
- The PA exhibits configured amplitude/phase behavior and delayed memory terms.
- Complex least-squares postdistortion reduces error on the training capture.
- Later rounds are fitted to the signal really sent, and the best round is kept. No correction is applied when none helps.
- Leakage matches a separate measurement and hand-made tones.
- On an independently seeded held-out OFDM waveform, DPD materially lowers worst adjacent/channel leakage and improves gain-calibrated EVM; its PAPR is reported.
- CLI writes summary, adaptation history, held-out IQ/spectrum CSVs, and AM-AM/AM-PM, ACLR, and spectrum figures.
- The improvement holds on several unseen signals, and for an amplifier with a different formula.
- Each of twenty-two single-rule faults must make a test fail.
