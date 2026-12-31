# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The motor equations, trajectory and table lookup are correct. Problems corrected:

- **A steady load left a permanent error.** The position loop had no integral action, so 0.2 N·m left it about 20 µm off. It now corrects itself to 0.05 µm. The integral is held while the current or voltage limit is reached.
- **The 97% improvement assumed perfect knowledge.** The correction table was a copy of the simulated disturbance. It now has a 1 degree angle error and a 5% size error, and improves the moving error by about 30%. With 2 degrees or more it makes the error worse. The report lists this.
- **The example did not show what the README described.** The motor turned 6% of a revolution and the result was one resting position. It now makes a full turn, past 24 disturbance cycles, and the main result is the error while moving.
- The table torque arrived late because of the current loop. It is now looked up slightly ahead.
- Position was compared with the command from one step earlier.
- Damping was weak with the heavy payload (0.26). It is now 0.81.
- Missing settings were accepted or failed with an unclear message.
- All twelve planted faults passed the tests. The gate now catches twenty-two.

## Remaining limits

The controller knows the payload's inertia, friction and exact position. Sensor resolution, inverter switching, magnetic saturation, backlash and flexing are not modeled. If the voltage limit is reached for much of a move, the axis arrives late. Micrometers are a conversion through an assumed screw pitch, not a claim of accuracy.
