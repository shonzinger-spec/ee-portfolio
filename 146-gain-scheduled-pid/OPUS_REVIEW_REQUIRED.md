# Opus review required

Please independently check the nonlinear pump equations, static feed-forward inverse, local gain/time-constant tuning, operating-point interpolation, setpoint-change transfer logic, derivative filter, and anti-windup behavior. Re-run all 6 tests, the constant-midpoint schedule mutant, and the CLI artifact checks. Examine the result carefully: the schedule lowers peak error and saturation here but has worse aggregate RMSE than the fixed midrange controller.

The model is normalized and synthetic. Do not present its outputs as pump sizing, real-time hardware performance, or a safety claim.
