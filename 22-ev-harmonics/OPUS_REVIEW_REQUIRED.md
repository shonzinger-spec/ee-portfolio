# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The charger currents, the frequency analysis, the distortion totals and the filter impedance formulas are correct. Problems corrected:

- **The filter worked only with exact parts.** It was tuned to the fifth harmonic exactly. With its capacitor 10% low, distortion rose from 5.5% to 6.6%, worse than no filter; at 20% low it reached 12.7%, above the 8% limit. The filter is now chosen for its worst result over capacitors 20% low to 10% high and a grid from half to twice as strong. It is tuned to 4.5 instead. The result with exact parts is less good, 3.8% instead of 3.0%, but the worst case is 4.6%.
- **Even-harmonic limits followed the 2014 edition** while labeled 2022. They now follow the 2022 rule as published summaries describe it: half the table value up to the sixth, the full value above.
- **The description suggested that staggering the chargers lowers the distortion figure.** It cancels only the switching ripple, which lies far above the 50th harmonic and is not part of that figure.
- A record with a partial cycle gave false harmonics. It is now refused.
- Missing settings were accepted.
- Ten of eleven planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

The text of IEEE 519-2022 was not available, so its limits were checked only against published summaries. All chargers are assumed to have the same harmonics in the same phase, which is the worst case for low orders. The filter creates a resonance near order 4.2 that amplifies currents there about four times; this fleet has none at that order, but other equipment might. The filter also supplies about 630 kvar at all times. Harmonics already on the grid, the filter's own current and voltage ratings, and voltage distortion are not studied.
