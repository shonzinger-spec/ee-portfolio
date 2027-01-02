# Lyapunov function and control law

The Lorenz equations are

```text
xdot = sigma (y - x) + u
ydot = x (rho - z) - y
zdot = x y - beta z
```

Choose the positive-definite, radially unbounded scalar candidate

```text
V(x,y,z) = 1/2 (x² + y² + z²)
```

Without control, its derivative includes the cross term `(sigma + rho)xy`. Add the x-channel state feedback

```text
u = -(sigma + rho)y - kx,     k > 0
```

Then the `xy` terms cancel exactly, yielding

```text
Vdot = -(sigma + k)x² - y² - beta z² < 0
```

for all nonzero states when `sigma`, `beta`, and `k` are positive. The continuous-time, exact-model, unsaturated closed loop therefore has a strict quadratic Lyapunov decrease toward the origin. The simulation integrates with fixed-step RK4; its sampled `Vdot` field is `q · dq/dt` with the control that acts at that moment.

## Less than ideal feedback

`robustness.csv` repeats the run from the moment the feedback starts:

- **Limited control:** the computed control is cut off. The cross terms no longer cancel, so `V` may rise for a while.
- **Updates at intervals:** the control is computed from the state at each interval and then held.
- **Noise:** independent random errors are added to the three measured states at every time step.
- **Changed system:** rho changes when the feedback starts, but the controller keeps using 28.

None of these cases is covered by the proof. They are simulations from one starting point.

## Limits

The example uses a chaotic parameter set until feedback is enabled. Delays, unmeasured states and physical satellite dynamics are not represented. The mathematical result applies to this constructed Lorenz system and should not be transferred to a real plant without a separate model and proof.
