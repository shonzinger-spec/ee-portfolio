# Discrete model and saturation limits

The synthetic axis is a sampled double integrator with state `x=[position, velocity]` and zero-order-held acceleration:

```text
x[k+1] = A x[k] + B a[k]
A = [[1, Ts], [0, 1]]
B = [[Ts²/2], [Ts]]
a_raw = Kp (position_ref - position) - Kv velocity
Kp = 1/Ts², Kv = 3/(2 Ts)
```

These gains make `(A - B K)² = 0`, giving a two-update response for a constant reference in the ideal linear unsaturated model. The actuator path clips acceleration, quantizes it to a signed 12-bit DAC code, clamps the code to ±2047, and maps the integer code back to applied acceleration. Quantization can leave a small residual; saturation can lengthen the move and invalidate the two-update result.

The demonstration starts with a deliberately DAC-aligned small step that reaches the target in two updates, then makes larger saturated moves and returns to a low target. The final tolerance statistics are generated from this scenario. No encoder noise, jerk limit, motor torque dynamics, backlash, or real machine is modeled.
