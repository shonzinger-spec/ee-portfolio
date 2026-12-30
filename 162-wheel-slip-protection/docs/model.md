# Wheelset and adhesion model

The wheelset state is angular speed `ω`; the vehicle state is forward speed `v`. Slip ratio is `s = max(rω − v, 0) / max(v, v_floor)`. Each surface uses a synthetic adhesion relation that rises as `μ_peak x exp(1 − x)` up to `x=s/s_peak=1`, then decays toward a configurable residual sliding fraction of peak adhesion. Rail force is `F = μ(|s|) N` and always acts to reduce the slip, so a wheel that turns slower than the vehicle is dragged forward.

The wheel equation is `J dω/dt = T − F r`; vehicle acceleration is `dv/dt = F/m`. Near zero slip the rail force is very stiff, so each control sample is divided into enough steps for the slip error to shrink by at most 40% per step. The tests compare this with an independent fine-step solution, check the energy balance, and confirm that results change by less than 5% when the control sample changes from 0.5 to 5 ms.

Sensor speeds are rounded to a configurable resolution and passed through a first-order low-pass filter. The sampled controller enters limiting when slip exceeds 0.04 or the slip speed exceeds 0.5 m/s. It cuts the torque cap quickly, down to a small floor. When slip has stayed below the release threshold for 20 samples, torque resumes at 75% of the value that caused the slip, then climbs slowly to look for more grip. The motor has separate limits for rising and falling torque.

The slip threshold is a compromise: peak grip is at a slip of 0.018 on the dry curve and 0.075 on ice, and the controller does not know the surface.

## Limits

This is a single-axle, traction-only simulation. The controller is given the true vehicle speed (with resolution and filtering); a real train whose axles are all driven has no such reference. A speed resolution of 0.05 m/s halves the final speed, because slip at low speed can no longer be measured, and a 50 ms filter raises peak slip to about 0.2. It omits drivetrain compliance, wheel/rail multi-body dynamics, brake pressure and wheel-slide protection, traction motor current limits, track geometry, sanding, thermal effects, sensor faults, calibrated adhesion maps, and safety certification. The synthetic conditions demonstrate controller logic only. The “ice” and “leaf” labels do not imply validated coefficient values.
