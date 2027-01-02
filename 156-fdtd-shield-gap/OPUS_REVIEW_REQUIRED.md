# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The wave equations were correct. In open space the field matches the exact solution, mostly within 5%. Problems corrected:

- **There was no shielding figure.** The leakage ratio compared the strongest points, which lie right at the source and in the gap. The program now also runs the same source without the box. Shielding is how much weaker the field outside becomes.
- **The field had not settled.** An ideal empty metal box rings for a very long time. The result kept changing by more than 10% even after seven times the old running time. The program now runs until the field repeats itself, and says if it does not.
- **The box was unrealistically empty.** Boards and cables inside a real box absorb energy. The space inside now has a small conductivity as a stand-in. It can be set to zero.
- **The recorded probes started halfway through the run,** so the arrival of the wave could not be seen, although the README asks for it. They now start at the beginning.
- A new study compares gaps and frequencies.
- Eight of ten planted faults passed the tests. The gate now catches twenty-one.

A duplicate set of outputs was removed.

**What the study shows:** shielding depends on frequency as much as on the gap. With the same 45 mm gap it ranges from 3 to 50 dB. Near some resonances, a box with a wide gap makes the field outside stronger than no box at all, by up to 10 dB.

## Remaining limits

The simulation is flat: box, gap and source extend endlessly in the third direction. Real boxes leak less through a short slot of the same width, or differently. The absorption is an invented value, and near resonances the result depends on it. The edges of the grid reflect a little, which causes errors up to about 12% near them, or 1 dB. Nothing here predicts an EMC test.
