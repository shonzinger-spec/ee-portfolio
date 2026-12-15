# Opus review required — Prompt 78

Status: **pending independent review; not independently verified**.

Please independently verify:

- Pu-238 mass-to-atoms/activity conversion, decay constant, half-life, and thermal-power units against the linked NASA references.
- The lumped thermal-gradient relation, Seebeck temperature/aging equation, resistance drift, matched-load power formula, and initial electrical calibration.
- Re-run `python3 -m unittest discover -s tests -v`, `sh tests/negative_gate.sh`, and the 50-year CLI command in `docs/verification.log`; compare results.
- Challenge the thermocouple drift rates and thermal-gradient law. They are synthetic because no material- or mission-specific test data is provided.
- Confirm the model is not framed as an RTG design, radiation/safety assessment, fuel inventory, or mission power guarantee.

Do not mark independently verified until isotope arithmetic, thermoelectric equations, and limits have been checked.
