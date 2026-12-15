# Model and interpretation

## Stator force and feed-forward current

The electrical angle is `θe = 2π fe t`. Two saturated quadratic stator force waves use spatial orders 6 and 12, with amplitudes proportional to `iq² / (1 + (iq/Isat)²)` and explicit phase offsets. An effective radius maps their sum into torque ripple. A nonlinear torque-current curve with a cubic saturation term supplies the local `dT/diq` gain used by the feed-forward controller.

For each order, the controller generates a q-axis harmonic current opposite the estimated torque wave. The known first-order current-loop time constant is compensated with phase advance. A discrete current-loop response and total q-axis current limit are applied before calculating residual torque. The residual drives a single-mode torsional mount model; its angular acceleration times an effective radius is reported as a vibration proxy.

## Limits

This example assumes the force harmonic amplitudes, phases, torque-current curve, and current-loop delay are known exactly. It does not implement a closed-loop FOC, parameter identification, flux weakening, inverter voltage constraints, spatial finite-element model, cabin acoustic model, or sensor noise. The mount is one lumped mode. FFT torque amplitudes and mount acceleration are synthetic model comparisons, not measured dB, sound pressure, or production improvement claims.
