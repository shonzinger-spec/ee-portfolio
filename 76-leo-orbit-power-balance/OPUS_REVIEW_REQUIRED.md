# Opus review required — Prompt 76

Status: **pending independent review; not independently verified**.

Please independently verify:

- Kepler period, beta-angle calculation from inclination/RAAN/Sun direction, cylindrical-shadow eclipse half-angle, eclipse timing, and high-beta no-eclipse behavior.
- Solar array generation, communication load window, charge/discharge efficiency signs, SOC clipping, unmet-load accounting, and energy-balance residual.
- Run `python3 -m unittest discover -s tests -v`, `sh tests/negative_gate.sh`, and the three-day CLI command in `docs/verification.log`; compare outputs.
- Confirm 550 km eclipse metrics and all limits are stated as circular two-body / cylindrical-shadow / illustrative power assumptions, not real mission or flight guarantees.

Do not mark independently verified until the geometry and battery accounting have been checked.
