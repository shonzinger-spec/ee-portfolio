# Opus review required — Prompt 102

Status: implementation and local automated checks complete; **independent Opus verification is pending**.

Please review the source, test results, assumptions, and generated sample outputs. In particular, independently check:

1. The finite-volume stencil, harmonic dielectric face weighting, conductor flux integration, and Maxwell matrix sign convention.
2. The vacuum-capacitance duality used for L, including reference-conductor/boundary consistency and applicability to this cross-section.
3. Grounded outer-boundary and grid sensitivity; decide whether domain expansion and finer-grid runs are adequate.
4. SPICE element topology, K coupling convention, lumped-section limitations, and name handling.
5. Whether any test or artifact masks an error, and what independent benchmark is needed before engineering use.

Do not mark this project verified until findings are recorded here and in `docs/verification.log`. The example geometry and outputs are synthetic; no silicon or signoff accuracy claim is made.
