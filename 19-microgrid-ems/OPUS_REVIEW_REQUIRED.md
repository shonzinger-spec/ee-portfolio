# OPUS REVIEW REQUIRED — NOT YET VERIFIED

**Status: PENDING OPUS REVIEW.** The optimizer and generated dispatch have not been independently verified by Opus.

Please independently inspect `microgrid_ems/dispatch.py`, `tests/test_dispatch.py`, `run_dispatch.py`, and the generated evidence. Check:

- MILP decision-variable layout, constraint signs, diesel minimum/maximum coupling, startup indicators, battery mode exclusivity, SOC dynamics, efficiencies, and horizon boundary conditions.
- Objective units and whether grid, fuel, fixed, startup, degradation, and unserved-load costs are counted consistently.
- Sparse constraint construction, solver success handling, and edge cases including zero battery power and insufficient supply.
- Test coverage and whether the isolated disabled-battery mutant is rejected for the intended economic behavior.
- Reproducibility and consistency of the CSV, plot, and logged metrics.
- Whether assumptions and omitted network/operational constraints are plainly stated.

Record findings with file and line references. Do not change this status to verified without completing and documenting independent review.
