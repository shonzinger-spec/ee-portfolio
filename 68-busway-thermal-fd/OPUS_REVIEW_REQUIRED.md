# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The heat equation, its end conditions, the current in each section, the heating and the step limit are correct. Halving the time step or doubling the section length changes the 90.2 °C peak by less than 0.05 °C. Problems corrected:

- **The afternoon demand peak happened only on the first day** of a longer run. It now repeats daily.
- **The day started with a cold busway,** although power was already flowing at midnight. A day is now run first, so the recorded day starts and ends at the same temperatures. The peak did not change.
- **Effects left out of the model were named but not sized.** The results now show what they could do (see the README). Extra AC resistance in thick bars could raise the peak by 8 to 24 °C; radiation from painted surfaces could lower it by 23 °C.
- The heatmap had no position labels.
- Missing settings were accepted.
- Nine of ten planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

The peak is uncertain by tens of degrees, because it depends on airflow, surface finish and bar shape, which are assumed. AC resistance and radiation are off by default and are added as single numbers, not calculated from the bar shape. The enclosure, joints, contact resistance and unequal phases are left out. This is not a rating or a safety check.
