# Prompt 98 specification

Build a time-domain Python simulation of two connected liquid tanks. The plant must use nonlinear inlet-valve flow and gravity-driven intertank/outlet flow. A slower outer tank-level PID regulates the second tank and generates a dynamic flow setpoint; a faster inner flow PI tracks that setpoint by moving a nonlinear valve. Integrate levels and actuator response, support time-varying level setpoints and supply-head disturbances, and emit time-series artifacts and summary metrics.

Use SI units (meters, seconds, cubic meters per second). Reject non-finite/non-positive dimensions and time periods, non-monotone schedules, invalid level bounds, and invalid PID output ranges. Report model assumptions and avoid claims about actual industrial performance.
