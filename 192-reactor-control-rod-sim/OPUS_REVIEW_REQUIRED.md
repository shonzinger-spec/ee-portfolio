# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The point-kinetics and temperature equations, their linear design model and the equilibrium are correct; growth rates match the inhour equation within 2%. Problems corrected:

- **Power fell far below its target.** For a step from 1.0 to 0.8 it dipped to 0.70, and for a target of 0.4 to 0.20. The controller kept accumulating correction while the rod was already moving at full speed. That is now held, and the dip is 0.795.
- **The rod never rested.** It stepped back and forth about four times a second at steady power. It now holds while flux is within 0.004 of the target.
- **The saved data had no row for time zero and two for the last instant.** Each row is now the state at its own time, once.
- All eleven planted faults passed the tests. The gate now catches seventeen.

Settling time changed from 3.6 to 1.45 s, and peak reactivity from 0.00205 to 0.00115.

## Remaining limits

The controller sees every state exactly, including the precursor concentrations, which cannot be measured. Rod worth is constant. In the rod-held comparison nothing disturbs the model, so its flux simply stays at 1.0; it shows that the target alone does nothing, not how feedback handles a disturbance. For a target of 0.1 the rod reaches the end of its travel. There is no protection system. This is a classroom model and must not be used for a real reactor.
