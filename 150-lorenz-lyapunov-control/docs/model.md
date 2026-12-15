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

for all nonzero states when `sigma`, `beta`, and `k` are positive. The continuous-time, exact-model, unsaturated closed loop therefore has a strict quadratic Lyapunov decrease toward the origin. The simulation integrates with fixed-step RK4; its sampled `Vdot` field evaluates the analytic continuous derivative at each state.

## Limits

The controller has an unconstrained scalar input and uses the exact Lorenz equations. The example uses a chaotic parameter set until feedback is enabled. No actuator limit, delay, noise, uncertainty, sensor model, or physical satellite dynamics are represented. The mathematical result applies to this constructed Lorenz system and should not be transferred to a real plant without a separate model and proof.
