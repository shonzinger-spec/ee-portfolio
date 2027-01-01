# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The force formula, the paired comparison and the frequency analysis are correct. Problems corrected:

- **The 98% reduction was too good.** It assumed that the injected current does not change the force it is meant to cancel. It does. With that included, the old method removes 78%. The controller now allows for its own effect and removes the 6th and 12th orders almost completely. The injection also creates weaker ripple at the 18th and 24th orders, so the total falls by 90%.
- **Perfect knowledge of the motor was assumed without showing what that is worth.** The results now include wrong knowledge. With the rotor angle read 5° wrong the reduction is 43%, and at 10° the ripple gets worse.
- **Torque rose faster at high current,** although the term was called saturation. Its sign is now right, so torque levels off.
- **The current limit failed in reverse:** 75 A against a limit of 65 A. It now holds both ways.
- **The vibration level was about 9% too high,** because of a coarse time step. The mount is now solved exactly.
- The controller was treated as instant. It now has one control period of delay and holds its output, as a real one does, and allows for both.
- Missing settings were accepted.
- Nine of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The motor, forces and mount are invented. Radial forces are turned into torque ripple with one fixed radius, and the mount has one vibration mode, so "vibration" is only a stand-in, not sound. Results depend on speed: at a third of the example speed, the new higher orders fall near the mount's resonance, and vibration falls by only about 22%. The injection costs about 2% of average torque. Current control is a simple lag, without voltage limits or sensor noise.
