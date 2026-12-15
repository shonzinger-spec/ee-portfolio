# OPUS REVIEW REQUIRED — Prompt 84

Status: implementation complete; **pending independent Opus review**. Do not mark independently verified until reviewed in a fresh context.

Check the sparse Fourier convolution against hand-derived cases, the real-signal positive-frequency amplitude factor, negative-frequency/conjugate handling, DC handling, coalesced frequency lines, order/mixing-term labels, IF-spur classification, and dBV reference. Review edge cases such as RF=LO, one zero input tone, exact IF-band edges, cancellation between polynomial orders, and the selected frequency grouping tolerance. Confirm all default values and claims directly against `docs/verification.log` and the code. Assess whether the model limitations prevent readers from interpreting results as actual mixer performance.

## Required reviewer response

- [ ] Inspect all model code, tests, CLI, docs, and generated files.
- [ ] Re-run `python3 -m pytest -q`, `python3 tools/negative_gate.py`, and `python3 -m rfmixer --output output`.
- [ ] Confirm the isolated LO-amplitude mutant is caught.
- [ ] Independently verify the two specified product frequencies and the second-order difference amplitude.
- [ ] Check CSV/JSON/SVG consistency and IF-band classifications.
- [ ] Report findings with file/line references and clearly state whether independently verified.

Limits: synthetic memoryless polynomial only; no device characterization, measured RF behavior, noise, filter response, or receiver performance was tested.
