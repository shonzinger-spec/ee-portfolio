# Plant and controller model

All quantities are dimensionless. The process has an actuator state `a` and flow state `y`:

```text
da/dt = (u - a) / tau_a(a),       tau_a(a) = 0.08 + 0.25 a
dy/dt = (-y + q(a) + Tz(a) da/dt + d) / tau_y(a)
q(a) = (1.9 - 0.5 a) a
tau_y(a) = 0.18 + 1.20 a
Tz(a) = 0.03 + 0.18 a
```

The local steady-state gain, poles, and the left-half-plane zero proxy vary with the operating point. The controller builds a reference-indexed lookup table. At each step, it linearly interpolates proportional, integral, and derivative gains and the steady-state feed-forward command. A filtered derivative acts on measured output, command limits are enforced, and back-calculation limits integrator windup. A gain change preserves the previous feedback contribution while allowing the new feed-forward command to take effect.

The scheduled tuning uses an approximate local gain and combined actuator/flow time constant. The comparison controller holds the midrange gains constant. This is a useful demonstration of scheduling tradeoffs, not a proof that schedule gains are optimal.

## Example result and limitation

For the six-step disturbance scenario, the scheduled run's peak absolute tracking error is 0.6243 and command saturation fraction is 0%; the fixed midrange run's values are 0.6988 and 7.11%. The scheduled run's overall RMSE is 0.1892, higher than the fixed run's 0.1494. The schedule reduces the peak error and saturation in this example but loses on overall RMSE. These are deterministic simulation outputs from `docs/verification.log`; no real pump is modeled.
