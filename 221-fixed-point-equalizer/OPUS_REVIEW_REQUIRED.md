# OPUS REVIEW REQUIRED — Prompt 4

Status: **PENDING independent review.** This request is not an approval.

Please independently inspect `src/equalizer.c`, `src/equalizer.h`, `tests/test_equalizer.c`, and `docs/spec.md`.

1. Re-derive the peaking, low-shelf, and high-shelf coefficient equations and verify the fixed-point scaling, gain table, rounding, and Q3.13 quantization.
2. Challenge CORDIC quadrant reduction and signed-shift portability at cardinal points and near quadrant boundaries.
3. Audit integer widths, signed overflow bounds, saturation, state update ordering, and the strict Jury stability check.
4. Challenge the frequency floor `max(20 Hz, floor(fs/96))`, including sample rates other than 48 kHz and the denominator resolution at the boundary.
5. Re-run `make clean test`, `make demo`, and `python3 tools/plot_response.py docs/response.csv docs/response.png`; confirm all documented outputs regenerate.
6. Add adversarial tests for extreme valid gain/Q/frequency combinations and examine coefficient quantization error, especially shelf DC/Nyquist gain and high-Q peaking.
7. Confirm no hardware performance, real-time, or audio-quality claim is implied by the synthetic evidence.

Record findings with file and line references. Do not mark this file approved until the independent review is complete.
