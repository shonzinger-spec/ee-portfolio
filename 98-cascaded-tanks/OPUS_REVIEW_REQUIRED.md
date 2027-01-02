# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The water balance, the flow formulas and the time stepping are correct, and match a separate equation solver. Problems corrected:

- **Good control depended on knowing the outlet exactly.** The controller calculates the flow it needs from the outlet's size. With that figure 20% wrong, the level was still 15 to 35 mm out after three minutes. The level controller was far too weak. It has been retuned, and is now within 9 mm after 80 seconds and within 3 mm at the end, for every case in `robustness.csv`.
- **The slow correction took many minutes.** The fixed-level example ended 10 mm off. It now ends 0.2 mm off.
- **An overflowing tank lost water without a word.** The loss is now counted and reported.
- **Levels that cannot be held were not mentioned,** for example when the supply pressure is too low. They are now named.
- The example file and the built-in settings smoothed the level signal differently. They now agree.
- Missing settings, negative gains and uneven control periods were accepted.
- Seven of ten planted faults passed the tests. The gate now catches twenty.

The example now runs for 300 seconds, with later changes, so that each effect can be seen separately.

## Remaining limits

The tanks, valve and settings are invented. Pipes have no length, so flow reacts at once. The supply pressure changes in a step, and no water flows back into the supply. Stability was checked in simulation for a few changed plants, not proven. The valve has no friction or dead zone.
