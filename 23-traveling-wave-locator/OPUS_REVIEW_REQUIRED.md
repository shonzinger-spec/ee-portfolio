# OPUS REVIEW REQUIRED — NOT YET VERIFIED

**Status: PENDING OPUS REVIEW.** The line model, timing estimator, and location accuracy have not been independently verified by Opus.

Please inspect `fault_locator/line.py`, `tests/test_locator.py`, `run_locator.py`, and generated evidence. Check:

- Distributed line parameter units, wave velocity and characteristic impedance, attenuation assumptions, and fault pulse model.
- Two-ended arrival convention and location equation signs, clock synchronization correction, sampling resolution, matched-filter lag offset, and sub-sample peak interpolation.
- Robustness against high impedance, noise, endpoint proximity, pulse width mismatch, and reflections.
- Whether tests actually establish the claimed simulated tolerance and whether the result is clearly distinguished from field accuracy.
- Reproducibility and consistency of logged outputs, CSV, and plots.

Record findings with file/line references. Do not change this status to verified without completing and documenting independent review.
