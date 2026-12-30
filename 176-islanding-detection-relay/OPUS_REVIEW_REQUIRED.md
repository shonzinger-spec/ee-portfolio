# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The passive limits, latch and regression arithmetic are correct. Problems corrected:

- **It tripped on a connected grid.** A frequency change of 0.1 Hz over one second caused a trip in 5 of 5 runs, as did a 0.1 Hz step and slow grid swings. The relay now removes offset and drift, uses a longer window, and requires the response to explain most of the variation.
- **No run included a separation.** The island was present from the first sample, although the README compares before and after. Separation time is now an input, and the demo separates at 1.5 s.
- **One missing reading stopped the relay with an error.** Single gaps are now tolerated, and lasting ones cause a trip.
- Low dither settings that were accepted caused trips from noise alone.
- The response measure added quantities with different units. It is now a ratio.
- There was no gate, and five of seven planted faults passed the tests. The gate now catches thirteen.

Detection after separation now takes about 0.8 to 1.2 s, against 0.2 to 0.4 s before. That is the cost of rejecting grid disturbances, and it stays within the two-second goal in every tested case.

## Remaining limits

Grid and island responses are assumed gains, not a circuit model. Swings near the dither frequency can cause a false trip, and weakly responding islands are missed. Multiple inverters are not modeled. No IEEE 1547.1 or relay-setting claim is made.
