# OPUS REVIEW REQUIRED — Prompt 88

Status: implementation complete; **pending independent Opus review**. Do not mark independently verified until a fresh-context review is complete.

Inspect the OFDM active-bin layout, complex memory-polynomial equation, PA coefficient stability, feature ordering and causal delay alignment, least-squares conditioning/ridge scaling, indirect-learning interpretation, training-only update selection, holdout separation, ACLR masks, EVM gain removal, and PAPR tradeoff. Confirm reported values from `docs/verification.log` and regenerate the plots. Challenge whether leakage improvement is driven by an artifact in the synthetic channel or metric definition.

## Required reviewer response

- [ ] Inspect code, tests, requirements, documentation, and output plots.
- [ ] Re-run `python3 -m pytest -q`, `python3 tools/negative_gate.py`, and `python3 -m dpd --output output`.
- [ ] Confirm the isolated DPD-bypass mutant is caught.
- [ ] Confirm training and validation use different seeds and validation data do not select coefficients.
- [ ] Independently verify both lower and upper adjacent-band measurements, EVM, PAPR, and coefficient layout.
- [ ] Report findings with file/line references and state explicitly whether independently verified.

Limits: synthetic baseband-only, device-unfitted behavioral simulation; no RF chain, thermal/bias memory, measured device, hardware, or regulatory validation.
