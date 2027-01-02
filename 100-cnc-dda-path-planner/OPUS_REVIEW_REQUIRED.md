# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Step counts, directions, end points and the speed profile are correct. Problems corrected:

- **The machine's acceleration limit could be exceeded.** A request for 5,000 on a machine limited to 120 was accepted. Requests above the machine's limits are now reduced, with a warning.
- **Single steps could come too fast.** The limit held for an axis's average speed, but its steps are not evenly spaced. An axis limited to 10 mm/s reached 15 mm/s between two steps. The limit now holds for the closest two steps, and the summary shows each axis's real top speed.
- **Steps lagged behind the ideal line by up to one step.** They now fall on both sides of it, never more than half a step away, which is the best possible.
- The plotted starting point was rounded differently from the planned one.
- Mistakes in the input file gave confusing errors.
- Seven of ten planted faults passed the tests. The gate now catches twenty-one.

The example takes 4.819 s instead of 4.810 s, because its Y axis used to run at 62 mm/s against a limit of 60.

## Remaining limits

The tool stops at every corner. Acceleration is limited along the path, not for each axis. It switches on and off at once, without a jerk limit. Limiting the closest two steps can slow a segment to as little as half of what perfectly even steps would allow. Motor torque, step pulse width and missed steps are not modeled.
