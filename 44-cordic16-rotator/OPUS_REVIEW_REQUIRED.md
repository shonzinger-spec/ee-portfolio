# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The turn angles, scale, quadrants and signs are correct. Every one of the 65,536 angles was checked. Problems corrected:

- **Results leaned low by half a step,** because extra digits were cut off. They are now rounded. The average error is zero and the largest fell from 2.9 to 2.5 steps of 1/32,768.
- **The delay was not tested,** although the README said so. A result must now appear exactly 16 clock edges after its angle is accepted, including when inputs have gaps, and a reset must discard work in progress.
- The tests covered 268 angles. They now cover all of them.
- The design notes gave the wrong format for the turn angles and an old number of tests.
- The site did not show the sine and cosine outputs. It now does.
- Four of eight planted faults passed the tests. The gate now catches sixteen.

## Remaining limits

The design synthesizes in Yosys, but timing was not analyzed and nothing ran on real hardware. Plus one cannot be represented, so it becomes 32,767 out of 32,768.
