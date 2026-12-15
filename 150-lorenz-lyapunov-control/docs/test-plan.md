# Verification plan

- Compare the closed-form Lyapunov derivative with `state · controlled_rhs(state)` over seeded random states.
- Check strict negativity over nonzero states and equality at the origin.
- Verify the feedback changes only the intended state equation and cancels the open-loop cross term.
- Simulate uncontrolled chaotic motion, enable feedback at the configured time, and check the Lyapunov value is nonincreasing and the final state converges near zero.
- Remove the cross-term cancellation from the controller and require the derivative-identity test to fail.
- Parse the trajectory CSV, JSON metrics, and SVG output.

Tests are numerical software checks on the exact Lorenz equations. They are not evidence of a physical actuator or safety behavior.
