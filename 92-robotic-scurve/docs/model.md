# Seven-segment rest-to-rest model

Each nonzero move is reflected to a positive displacement and uses the jerk sign sequence `(+J, 0, -J, 0, -J, 0, +J)`. The four jerk ramps share duration `tj`; the two constant-acceleration segments share duration `ta`; the center segment is constant velocity with duration `tv`. Exact state integration for one phase of duration `dt` and constant jerk `j` is:

`x' = x + v dt + a dt²/2 + j dt³/6`, `v' = v + a dt + j dt²/2`, `a' = a + j dt`.

For candidate peak speed `vp`, choose `tj=min(Amax/Jmax, sqrt(vp/Jmax))`, `ap=Jmax*tj`, and `ta=max(0, vp/ap-tj)`. Then the acceleration-side duration is `2tj+ta`, and the symmetric distance to accelerate and decelerate without cruise is `d0=vp*(2tj+ta)`. If `d0` at `vmax` fits within the requested displacement, use `vmax` and set `tv=(D-d0)/vmax`. Otherwise, bisection finds the peak speed for which `d0=D`, with no cruise. This covers triangular-jerk, acceleration-plateau, and cruise cases while respecting the symmetric rest-to-rest assumptions.

By default the joints share one progress curve `p(t)` from 0 to 1. Joint `i` moves by `D_i p(t)`, so its limits become `V_i/|D_i|`, `A_i/|D_i|` and `J_i/|D_i|` for `p`. The smallest of each is used. The joints then stay in proportion, and no limit is exceeded.

With `--independent`, first compute each minimum-duration profile, choose the longest duration, and stretch each shorter profile by factor `s=Tshared/Tmin`. Segment durations multiply by `s`; jerk divides by `s³`, so velocity and acceleration fall by `s` and `s²` respectively. A zero-displacement joint holds its position for the shared duration.

This does not accept arbitrary boundary velocity or acceleration, despite broader production-grade generators supporting those cases. The path is straight in joint space, not at the robot's hand. It omits actuator torque/current, link inertia, gravity, friction, collision/limit-switch enforcement, control latency, sampling/quantization effects, and closed-loop tracking. The constant jerk has intentional step changes at segment transitions. No hardware was controlled.

References:

- [Modern Robotics, Chapter 9: trajectory generation](https://hades.mech.northwestern.edu/images/2/2e/MR-largefont-v2.pdf#page=355), describing the seven stages for the S-curve time scaling.
- [Ruckig tutorial](https://docs.ruckig.com/tutorial.html), a reference implementation whose broader trajectory interface accepts current/target position, velocity, and acceleration with limits.
- [Berscheid and Kröger, jerk-limited real-time trajectory generation with arbitrary target states](https://arxiv.org/abs/2105.04830), describing a more general online trajectory generator.
