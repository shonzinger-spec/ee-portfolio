# Opus review required

**Status: awaiting independent review.** Codex implementation and local checks are not an Opus approval or plant validation.

Please review the raw source and rerun the CLI and pytest suite. In particular, check:

1. Swing-equation sign conventions, units, per-unit assumptions, and state ordering.
2. Whether the declared two-area equivalent, synthetic loading coefficients, and reduced PSS-to-torque path support the claims in the report.
3. Whether target-mode tracking and the 30% frequency-shift constraint avoid switching to a different eigenvalue branch.
4. Whether the robust objective genuinely improves damping across every included operating point and respects all bounds.
5. Whether the plotted small-disturbance response agrees with the modal report.
6. That the 1500 MVA base is not presented as plant data and no real network-wide inter-area mode, real-time deadline, standard compliance, nuclear safety, or operational tuning claim is made.

Any correction should be recorded with its rationale and fresh evidence. Do not use the generated settings on an operating generator.
