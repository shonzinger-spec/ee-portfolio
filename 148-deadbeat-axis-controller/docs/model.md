# Discrete model and saturation limits

The synthetic axis is a sampled double integrator with state `x=[position, velocity]` and zero-order-held acceleration:

```text
x[k+1] = A x[k] + B a[k]
A = [[1, Ts], [0, 1]]
B = [[Ts²/2], [Ts]]
a_raw = Kp (position_ref - position) - Kv velocity
Kp = 1/Ts², Kv = 3/(2 Ts)
```

These gains make `(A - B K)² = 0`, giving a two-update response for a constant reference while the acceleration stays within its limit. Simply clipping a larger request makes the axis arrive too fast and overshoot.

The controller therefore uses the discrete time-optimal switching law published by Han as `fhan`, with `h = Ts` and limit `r`. It is exact for `z[k+1] = z[k] + h v[k]`, `v[k+1] = v[k] + h a[k]`. The zero-order-held axis takes that form with `z = position - Ts·velocity/2 - reference`:

```text
d = r h²,  y = z + h v
|y| <= d:  s = h v + y
|y| >  d:  s = h v + sign(y) (sqrt(d (d + 8|y|)) - d)/2
a = -r · clip(s/d, -1, 1)
```

In the inner region, with no clipping, this reduces to the two-update law above. The result is rounded to a signed 12-bit DAC code, limited to ±2047, and converted back to acceleration. Rounding leaves a residual of about 0.1 µm and can cause an overshoot of up to about 25 µm.

Each trace row holds the state at its time and the command applied until the next row. Settling is counted in updates until position and velocity stay within tolerance. No encoder noise, jerk limit, motor torque dynamics, backlash, or real machine is modeled.
