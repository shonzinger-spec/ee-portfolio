# Verification checklist

- FastICA converges on a known mixed pair and yields uncorrelated estimates.
- Rank-deficient ICA input is rejected rather than silently separated.
- The maternal-reference correlation labels the maternal source; fetal source selection does not use hidden fetal truth.
- In high maternal crosstalk, the combined output improves generated fetal QRS F1 over the raw lead.
- In a lower fetal-amplitude/noisier mixture, separation retains measurable improvement over the raw lead.
- The LMS uses a bounded normalized step and the output path is deterministic for a fixed random seed.
- CLI writes valid summary JSON, a CSV with all traces, and a parseable SVG.
- An isolated mutant that selects the maternal component as fetal fails the QRS quality gate.

The test values describe only the exact synthetic fixtures in `examples/`.
