# Opus review required

This Prompt 52 project is ready for an independent fresh-context review. Please verify the implementation and the evidence, especially:

- Audit the force signs, sampled acceleration, interval energy interpretation, and conversion from wheel braking to motor-shaft limits.
- Check that regen DC energy never exceeds mechanical braking energy, the efficiency map, motor torque/power limits, or battery charge-power/SOC taper; friction plus regen mechanical energy must balance the braking demand.
- Independently inspect the EPA FTP-75 input provenance and parsing, the tests, the example run, and the mutant gate.
- Review limitations and confirm every numerical performance claim is traceable to `docs/verification.log` and labelled as simulated under illustrative vehicle/map assumptions.

Status: **pending Opus review**. This is not yet independently verified.
