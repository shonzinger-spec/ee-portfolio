# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

FastICA, the LMS update, component selection and event matching are correct, and truth is used only for scoring. Problems corrected:

- **It reported a heartbeat when there was none.** With no fetal signal it found 31 beats at about 123 bpm and gave no warning. A regularity score now decides whether a rate is reported.
- **Fast rates were misread.** The 0.30 s dead time turned 205 bpm into 69. The new rate estimate is correct from 110 to 240 bpm in the tests.
- **The noisier example was close to guessing.** Its F1 was typically 0.28 over 12 seeds, against 0.17 for random guesses. A band-pass filter raises it to about 0.58. The example record is still too weak and is reported that way; of 20 other records at this noise level, half give a rate, all within 2 bpm.
- Baseline wander of 0.2 (the example uses 0.04) reduced F1 from 0.85 to 0.04. The filter removes it.
- The adaptive filter made the main example slightly worse, although the README said it helped. It now runs only when needed.
- A disconnected maternal reference was not noticed.
- The gate now catches fifteen planted faults instead of one.

## Remaining limits

All data is synthetic, with nearly perfect rhythm and simple noise. The peak detector looks at size only. Thresholds would need to be set again for real recordings. No monitoring or diagnostic claim is made.
