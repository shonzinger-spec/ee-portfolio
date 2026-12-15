# Opus review required — Prompt 132

**High-risk educational simulation. Not for patient care, clinical dosing, or medical-device use.** All plant, monitor, control, and command values are synthetic and dimensionless.

Please inspect independently:

1. Whether PK-like state integration and Hill PD surrogate remain bounded and causal.
2. PI direction, integrator behavior, normalized command bounds, and slew limiting.
3. Whether stale/invalid monitoring latches a zero command and stays latched.
4. Whether scenario and logs distinguish model outputs from clinical measurements or doses.
5. Whether the hazard table properly identifies unmitigated hazards and avoids implying ISO 14971 compliance.
6. Whether negative-gate evidence catches a bypassed output clamp.

Evidence to review: `docs/verification.log`, `docs/risk_analysis.md`, `output/`, `tests/`, and `tests/negative_gate.sh`. No Opus approval has been recorded.
