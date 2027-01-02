# Verification plan

- Verify signed intertank flow and the square-root nonlinear valve law.
- Check nested loop timing, level setpoint tracking after a setpoint change and supply-head disturbance, bounded valve/levels, and mass-balance residual.
- Check inner flow tracking recovery after the head disturbance.
- Reject invalid PID/plant configurations and non-monotone setpoint schedules.
- Parse example CSV and JSON outputs and validate plot signature.
- Compare the tanks and valve with a separate equation solver, and the controller with hand calculations.
- Check control of plants that differ from the controller's assumptions, overflow accounting and warnings.
- Break twenty rules one at a time; a test must fail for each.

This is numerical verification against the synthetic equations and test scenarios, not formal stability, hardware, or industrial process validation.
