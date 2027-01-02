# Verification plan

- Check the pump curves, the gains and one controller step by hand.
- Check that every step of a run follows the pump equations and the target's limits.
- Small changes follow the intended first-order curve at low and at high flow.
- The command reacts at once to a change of the request.
- The scheduled controller settles after every change, overshoots less than low-flow gains, and passes on less noise than high-flow gains.
- The integral stops at a limit and can leave it.
- Settling time and overshoot are right for an artificial record.
- Wrong order, missing values and impossible settings are refused.
- Twenty-one rules are broken one at a time; a test must fail for each.

All checks use normalized equations and software simulation.
