# Verification plan

- Verify the inverse steady-flow map recovers virtual actuator commands.
- Check interpolated PID gains vary with reference, remain inside the lookup domain, and reject out-of-range requests.
- Confirm actuator, flow, and zero-proxy time constants vary across the operating range.
- Drive a long saturated error and require the command to remain bounded and the integrator finite.
- Run scheduled and fixed-gain cases with the same setpoints and disturbances; check the scheduled case's reported peak-error/saturation advantage and RMSE tradeoff.
- Replace interpolation with a constant midpoint value and require the gain-schedule test to fail.
- Parse both trace CSVs, the gain-table CSV, JSON metrics, and SVG output.

All checks use normalized equations and software simulation. They do not establish physical pump performance, functional safety, or industrial qualification.
