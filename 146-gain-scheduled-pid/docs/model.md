# Plant and controller model

All quantities are dimensionless. The process has an actuator state `a` and flow state `y`:

```text
da/dt = (u - a) / tau_a(a),       tau_a(a) = 0.08 + 0.25 a
dy/dt = (-y + q(a) + Tz(a) da/dt + d) / tau_y(a)
q(a) = (1.9 - 0.5 a) a
tau_y(a) = 0.18 + 1.20 a
Tz(a) = 0.03 + 0.18 a
```

## Target

The request passes through a first-order lag of `target_lambda_s`. Its speed is limited to what the pump reaches with the command at 0 or 1. The steady command for this target, plus the part needed to move it, is added directly. The PID only corrects the difference between target and flow.

## Gains

For a flow `r` with steady command `u`, the slope is `K = 1.9 − u`. Internal model control gives

`Kp = (tau_a + tau_y)/(K λ)`, `Ki = Kp/(tau_a + tau_y)`, `Kd = Kp tau_a tau_y/(tau_a + tau_y)`.

They are calculated at nine flows and interpolated at the requested flow. The derivative is smoothed. While the command is at a limit, the integral changes only in the direction that leads away from it.

## Comparison

Three controllers with the same structure keep the gains for the lowest, middle and highest flow. For every change of the request the program reports overshoot and the time until the flow stays within 0.02. It looks only at the time before the next change or disturbance; "not settled" means not within that time. Command shake is the command's movement caused by random sensor noise at flows below 0.35, divided by that noise.

## Limits

The controller uses the exact pump equations. Model errors, delays, sampling of real hardware and wear are not included, so the results say nothing about a real pump.
