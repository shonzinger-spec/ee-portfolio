# OPUS REVIEW REQUIRED — NOT YET VERIFIED

**Status: PENDING OPUS REVIEW.** The fleet waveform, FFT analysis, IEEE 519 screening, and filter sizing have not been independently verified by Opus.

Please review `power_quality/harmonics.py`, `run_analysis.py`, `tests/test_harmonics.py`, and generated evidence. Check:

- Waveform scaling, charger aggregation, interleaving phases, sampling coherence, FFT RMS scaling, harmonic extraction, THD, and TDD.
- IEEE 519-2022 Table 2 applicability, short-circuit ratio selection, harmonic-order bands, even-harmonic footnote handling, and generation-equipment treatment against a licensed copy.
- Whether the scenario is properly described as one aggregate installation at the PCC and whether synthetic pass results are clearly distinguished from compliance.
- LC shunt impedance, kvar/capacitance/inductance units, candidate search objective, resonance risks, and whether filtered spectrum arithmetic is consistent.
- Negative gate isolation and reproducibility of the output matrix, plot, and logs.

Record findings with file/line references. Do not change this status to verified without completing and documenting independent review.
