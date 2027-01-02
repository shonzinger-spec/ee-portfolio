# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The equations, the proof and the simulation are correct. The simulation agrees with a separate high-precision solver, and the published trajectory is unchanged. What was missing:

- **The ideal case was the only one shown.** The proof needs feedback that is exact, continuous and unlimited. A new study drops these conditions one at a time.
- **Slow updates make it fail, and this was not said.** With a new control value every 0.02 s it still works. Every 0.05 s it does not settle, and the control grows to about 1,000.
- It is robust in other ways: a limit of 10 on the control, instead of the 153 it normally uses, only makes it slower. An error in rho up to a factor of two hardly matters.
- The time to settle is now reported.
- Seven of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The study shows single runs from one starting point. They are examples and prove nothing for other starts. Noise, limits and slow updates were not combined. All three states are assumed to be measured.
