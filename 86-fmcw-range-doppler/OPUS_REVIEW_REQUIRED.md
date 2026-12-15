# OPUS REVIEW REQUIRED — Prompt 86

Status: implementation complete; **pending independent Opus review**. Do not mark independently verified until a fresh-context review is complete.

Review the radix-2 FFT, bit-reversal and twiddle conventions, range FFT/doppler FFT ordering, fftshift indexing, Hann normalization, range/velocity sign and scale, Nyquist checks, deterministic noise, local-peak selection, and output map axes. Specifically assess whether the direct analytic IF generation and uncoupled fast-time/slow-time model are clearly disclosed and whether the project is being described only as a reduced-order synthetic demonstration.

## Required reviewer response

- [ ] Inspect all code, tests, output artifacts, and stated model limits.
- [ ] Re-run `python3 -m pytest -q`, `python3 tools/negative_gate.py`, and `python3 -m fmcw --output output`.
- [ ] Confirm the Doppler sign mutant is caught.
- [ ] Independently verify the two recovered range/velocity pairs and map-axis calculations.
- [ ] Check CSV/JSON/SVG consistency and that no RF-carrier sampling or CFAR claim is implied.
- [ ] Report findings with file/line references and state explicitly whether independently verified.

Limits: synthetic analytic dechirped-IF model only; no automotive hardware, propagation, clutter, range-Doppler coupling, CFAR, or functional-safety verification.
