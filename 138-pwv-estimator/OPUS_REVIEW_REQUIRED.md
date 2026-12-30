# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The interpolation, bias and error arithmetic are correct, and the known delay is used only for scoring. Problems corrected:

- **The noisy result came from a lucky record.** It showed 10.3 ms of timing error; across 100 other records the typical error was 18.8 ms and the worst 32.7 ms. The search for a pulse's start began in the noise before it, so spikes were accepted. It now works back from the peak. On 100 records not used for tuning, the typical error is 5.2 ms and the worst 7.1 ms.
- **Fast heart rates failed.** Peaks closer than 0.45 s were ignored, so results broke down from about 133 beats per minute. Peak spacing now follows the measured beat, and rates above 150 are refused because the pulses overlap.
- **Beats could be mismatched.** A 0.9 s delay was reported as 0.07 s. Delays too long to match safely are now refused.
- **Noise gave a result.** Both signals must now repeat, at the same rate.
- The filter length was fixed in samples and so changed with the sample rate. It is now 14 ms.
- Velocity was the average of each beat's ratio, not the documented path length over mean delay.
- Nine of ten planted faults passed the tests. The gate now catches eighteen.

## Remaining limits

Estimates run about 4 ms late because the two pulses have different shapes. Noisy records still lose beats: 17 to 24 of 24 matched, typically 22. The fine interpolation changes the error by about 0.01 ms, so it adds almost nothing here. Two repeating signals cannot show whether a whole extra beat has passed. All signals are synthetic; this is not a medical measurement.
