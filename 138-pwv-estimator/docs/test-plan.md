# Verification checklist

- Cubic upsampled zero-crossing recovers a known fractional-sample crossing.
- Crossing utility rejects invalid/non-rising brackets and invalid factors.
- Low-noise synthetic signals match all generated beats and recover mean transit within 6 ms.
- Noisier input retains at least 20 paired beats and reports RMSE below 15 ms for its declared fixture.
- Increasing the upsample factor reduces nominal grid spacing without materially worsening error.
- CLI emits parseable JSON, a CSV waveform/foot trace, and a valid SVG.
- A disposable mutant bypassing both causal moving-average filters fails the noisy-case error gate.

These criteria test only deterministic synthetic records, not clinical accuracy.
