# Opus review required

This Prompt 54 project is ready for an independent fresh-context review. Please verify:

- The 45 °C, 50 °C, and 55 °C boundaries and current derates, including the latched cutoff behavior.
- BMS frame checksum, sequence, freshness, and fail-safe behavior; inspect the intentionally corrupted-frame path.
- CC/CV current limiting, per-cell terminal voltage protection, station voltage/power limits, current-loop slew, SOC integration, and thermal energy balance.
- The normal example, tests, and mutant gate against `docs/verification.log`; confirm numerical outputs are clearly labelled simulated and no safety/hardware claim is made.

Status: **pending Opus review**. This is not yet independently verified.
