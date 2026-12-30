# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The slip definition, adhesion curve and sensor path are correct. Problems corrected:

- **A wheel whose torque was cut could not slow down and grip again.** Rail force was limited to motor torque divided by radius, so the net torque on a slipping wheel never became negative. Force now depends on slip alone.
- **The result depended on the time step.** Final speed was 3.6 m/s at 1 ms and 1.0 m/s at 5 ms. It is now 8.6 m/s, within 5% from 0.5 to 5 ms.
- **On leaves and ice the limiter was worse than no limiter**, using about a fifth of the available grip. That followed from the force error and from a slip threshold well below peak grip. It now uses 64 to 73% on slippery surfaces, against about 20% without it.
- The startup ramp was limited by the recovery rate, so full torque was never reached on dry rail.
- NaN slip thresholds were accepted and switched off the limiter. Surfaces listed out of order were accepted and then ignored.
- None of eight planted faults was caught by the tests. The gate now catches thirteen.

All published numbers for this project have changed.

## Remaining limits

Adhesion curves and parameters are illustrative. True vehicle speed is assumed to be available, and poor speed resolution hurts the limiter. Sensor faults, braking, sanding, multiple axles and drivetrain flexibility are not modeled. No rail-safety claim is made.
