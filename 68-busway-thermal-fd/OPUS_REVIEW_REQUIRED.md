# Opus review required — Prompt 68

Status: **pending independent review; not independently verified**.

Please independently verify:

- The 1D heat equation units and explicit stencil, zero-flux boundaries, combined stability guard, and 24-hour sampling schedule.
- Downstream rack-power aggregation, three-phase current calculation, I²R heating per length, temperature-dependent resistivity, effective three-bar thermal capacitance/conductance, and convective loss sign.
- The material constants against the linked references and whether the assumed `h(v)` formula, airflow profile, conductor geometry, and boundary conditions are clearly marked as illustrative.
- Run `python3 -m unittest discover -s tests -v`, `sh tests/negative_gate.sh`, and the full 24-hour CLI; compare the output metrics with `docs/verification.log`.
- Review the synthetic default peak of 90.18°C and confirm it is not framed as a rating, ampacity, compliance, or real busway safety result.

Do not mark this as independently verified until the equations, units, thermal properties, and outputs have been checked.
