# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The axis equations, the two-update gains and the DAC range are correct. Problems corrected:

- **Moves overshot badly, and nothing said so.** Clipping the two-update law made a 20 mm move reach 32.6 mm and take 51 updates to settle. A 1 m move overshot by 96% and swung for 33 seconds. The controller now uses the discrete time-optimal law, which accelerates, brakes in time, and becomes exactly the two-update law near the target. The same 20 mm move takes 16 updates, against 14 for the fastest possible, and overshoots by 7 µm because of DAC steps.
- **Each saved row held the position of the next time step.** Rows now hold the state at their own time.
- The summary reported neither overshoot nor settling time. It now gives both for every move, with the clipped law for comparison.
- A reference change after the end of the run was silently ignored, and fractional DAC resolutions were accepted. Both are refused.
- All ten planted faults passed the tests. The gate now catches seventeen.

## Remaining limits

Position and velocity are known perfectly, and the axis is a pure mass. With 0.1 mm of position noise the two-update gains amplify it enough to reach the acceleration limit. Friction, flexing, motor delay, and speed and travel limits are not modeled, so this is not a machine controller.
