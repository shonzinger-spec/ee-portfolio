# Opus review required — Prompt 136

**High-risk firmware example; not medical firmware.** Do not infer a real 50 ms shutdown guarantee, MISRA-C compliance, or clinical pressure limits from host tests.

Please review:

1. Safe initialization, fault latching, reset preconditions, unsigned timer arithmetic, and state transitions.
2. Whether every invalid/stale/bubble/leak/pressure/watchdog path forces motor-off and clamp-closed outputs in the same step.
3. Whether `sensor_age_ms` and missed-task timeouts are unambiguous and protect against integer wraparound.
4. Whether the claims distinguish function-level simulation from MCU worst-case execution/actuator response.
5. Whether the C style is accurately described as MISRA-inspired rather than compliant.
6. Whether the motor-enable bypass mutant and strict compiler/sanitizer evidence are meaningful.

Evidence: `docs/verification.log`, `docs/risk_analysis.md`, `tests/test_pump_controller.c`, and `tests/negative_gate.sh`. No Opus sign-off is recorded.
