# OPUS REVIEW REQUIRED — NOT YET VERIFIED

**Status: PENDING OPUS REVIEW.** This project has not been independently verified by Opus. Review before treating its equations, outputs, or safety-related behavior as correct.

Please independently inspect `battery_model/cell.py`, `tests/test_cell.py`, `run_simulation.py`, and the captured run artifacts. Check:

- Units and sign convention in coulomb counting, polarization voltage, terminal voltage, heat generation, and thermal loss.
- OCV interpolation and behavior at SOC bounds; status flags when SOC or temperature limits are crossed.
- Arrhenius reaction-rate units, reacted-fraction bound, reaction heat, and whether the numerical solver adequately resolves rapid thermal feedback.
- Whether tests actually detect incorrect current signs, missing heat terms, bad limits, and nondeterministic results; add or recommend adversarial checks.
- Reproducibility of the logged run and consistency of CSV/plot values with the simulator.
- Whether the assumptions and limitations are clear enough to prevent interpreting this simplified demonstration as a validated battery safety model.

Record findings with file and line references. Do not change this status to verified without completing and documenting an independent review.
