# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The motion profile is correct. Three thousand random moves matched the exact shortest time and stayed within every limit. Problems corrected:

- **Joints finished together but did not move in step.** With different limits, they could be 12% of the move apart on the way, so the robot did not follow a straight line between the joint positions. They now share one progress curve, as fast as all limits allow together. The old behavior is available with `--independent`.
- **The last exported step could be shorter than the others,** for example 0.3 ms instead of 2 ms. A controller that plays the rows at a fixed rate would finish with a small jump. The move is now slowed by less than one sample, so that it ends exactly on the last row.
- **Mistakes in the input file gave confusing errors.** Each now names the joint and the problem.
- Nine of ten planted faults passed the tests. The gate now catches twenty-two.

In the published example the first joint limits the whole move, so its motion and the duration are unchanged. The second joint now follows a smoother curve.

## Remaining limits

A straight line between joint positions is usually a curve at the robot's hand. When different joints set different limits, the straight move takes longer than the independent one. Moves start and end at rest. Forces, joint end stops, collisions and how well a real controller follows the plan are not included.
