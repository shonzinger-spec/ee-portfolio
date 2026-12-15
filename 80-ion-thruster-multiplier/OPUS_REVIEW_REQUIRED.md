# OPUS REVIEW REQUIRED — Prompt 80

Status: implementation complete; **pending independent Opus review**. Do not mark independently verified until the review below is complete.

Review the project in a fresh context. Check the equations, state-update ordering, load-current distribution, source-sag coupling, configuration validation, test sensitivity, and artifact generation. Confirm the default output and the stated limitations directly from `docs/verification.log` and the code. Look for numerical artifacts, hidden unit errors, phase/aliasing errors, and claims that exceed the reduced-order model.

## Required reviewer response

- [ ] Inspect all code and documentation, including the model assumptions.
- [ ] Re-run `python3 -m pytest -q` and `python3 -m ion --output output`.
- [ ] Confirm the isolated diode-drop mutant fails the baseline acceptance criterion.
- [ ] Check that CLI artifacts are current and mutually consistent.
- [ ] Report findings with file/line references; distinguish blockers from suggestions.
- [ ] Confirm explicitly whether the project is independently verified. Do not infer this status from the implementation author's tests.

Limit: reduced-order educational simulation only. No MNA, device qualification, engine integration, radiation, insulation, thermal, safety, or flight validation is provided.
