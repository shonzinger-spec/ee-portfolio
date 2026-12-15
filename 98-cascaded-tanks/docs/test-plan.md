# Verification plan

- Verify signed intertank flow and the square-root nonlinear valve law.
- Check nested loop timing, level setpoint tracking after a setpoint change and supply-head disturbance, bounded valve/levels, and mass-balance residual.
- Check inner flow tracking recovery after the head disturbance.
- Reject invalid PID/plant configurations and non-monotone setpoint schedules.
- Parse example CSV and JSON outputs and validate plot signature.
- Run an isolated mutant that disables the outer-to-inner flow-setpoint path; tracking tests must fail.

This is numerical verification against the synthetic equations and test scenarios, not formal stability, hardware, or industrial process validation.
