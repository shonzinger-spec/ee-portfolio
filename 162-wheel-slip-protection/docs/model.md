# Wheelset and adhesion model

The wheelset state is angular speed `ω`; the vehicle state is forward speed `v`. Slip ratio is `s = max(rω − v, 0) / max(v, v_floor)`. Each surface uses a synthetic adhesion relation that rises as `μ_peak x exp(1 − x)` up to `x=s/s_peak=1`, then decays toward a configurable residual sliding fraction of peak adhesion. Available rail force is `μ(s) N`; actual traction force is limited by both adhesion and motor torque `T/r`.

The wheel equation is `J dω/dt = T − F r`; vehicle acceleration is `dv/dt = F/m`. A fixed request is ramped at startup. Sensor speeds are rounded to a configurable resolution and passed through a first-order low-pass filter. The sampled controller enters limiting after a configurable number of samples above slip/slip-speed thresholds. It reduces its torque cap at a fast rate but leaves a small configurable torque floor, then restores the cap more slowly after a lower release threshold persists for a configured duration. Motor torque itself has a bounded falling slew.

## Limits

This is an explicit Euler, single-axle, traction-only simulation. It omits drivetrain compliance, wheel/rail multi-body dynamics, brake pressure and wheel-slide protection, traction motor current limits, track geometry, sanding, thermal effects, sensor faults, calibrated adhesion maps, and safety certification. The synthetic conditions demonstrate controller logic only. The “ice” and “leaf” labels do not imply validated coefficient values.
