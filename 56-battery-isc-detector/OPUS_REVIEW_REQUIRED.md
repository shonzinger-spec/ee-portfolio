# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The state equations, covariance form and leakage Jacobian are correct, and there were no false alarms on 24 healthy batteries. Problems corrected:

- **One missing reading switched off detection for that cell**, with no warning, because it turned the whole filter state into NaN. Missing readings are now skipped and lasting ones reported.
- **Detection time depended on the cell's size.** The log gave 3.2 h; across 24 other random batteries it was 2.9 to 16 h, and 13 exceeded the 8 h the test allows. The voltage check now allows for each cell's capacity, and the spread is 2.0 to 3.0 h. A 320 Ω short is found in 8 of 8 batteries, against 1 of 8.
- **A frozen voltage sensor was reported as a short.** It is now a sensor fault.
- The alarm switched off again once the leaking cell was empty. It now latches.
- A gap in the record was treated as one normal step.
- The notes gave a 20-minute pulse interval; the code uses 30.
- Most planted faults passed the tests. The gate now catches seventeen.

## Remaining limits

The detector is tested on data from the same simple model it assumes. Shorts of 640 Ω and above were not found within 18 hours. Slow sensor drift can look like a leak. No real-cell or thermal-runaway claim is made.
