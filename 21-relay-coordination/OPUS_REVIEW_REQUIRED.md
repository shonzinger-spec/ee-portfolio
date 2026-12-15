# OPUS REVIEW REQUIRED — NOT YET VERIFIED

**Status: PENDING OPUS REVIEW.** The curve implementation, setting search, and coordination conclusions have not been independently verified by Opus.

Please inspect `relay_coord/coordination.py`, `relay_coord/scenarios.py`, `tests/test_coordination.py`, and generated evidence. Specifically verify:

- Curve coefficients/equation against a licensed IEEE C37.112 edition and relay manufacturer documentation; note that C37.91 covers transformer protection guidance rather than inverse curve equations.
- CT scaling, PSM, load pickup margins, pickup sensitivity, TDS bounds, and the backup coordination interval at each fault location.
- Whether fault currents and topology represent a physically consistent radial feeder and whether the optimization objective is adequately described.
- Whether miscoordination flags, no-solution handling, and the isolated margin mutant are meaningful and robust.
- That README claims and generated matrix/plot/log match the implementation and remain explicitly illustrative.

Record findings with file and line references. Do not change this status to verified without completing and documenting independent review.
