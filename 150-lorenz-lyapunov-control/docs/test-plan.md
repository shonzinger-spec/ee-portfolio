# Verification plan

- Check the equations, the control and the Lyapunov derivative by hand and for other parameters.
- Compare free and controlled motion with a separate high-precision solver.
- Feedback starts exactly on time, and the Lyapunov function then never rises.
- Limits, held values, noise and a changed rho act as described, and only after the feedback starts.
- Updates every 0.02 s work; updates every 0.05 s fail.
- Wrong settings are refused.
- Twenty rules are broken one at a time; a test must fail for each.
