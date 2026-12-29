# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The detector found every complete beat from 30 to 200 beats per minute. Four problems were corrected:

- The starting thresholds used the whole first second while the README called the detector causal. Beats in that second now carry the time at which they become known, and a test changes later samples to confirm earlier decisions stay fixed.
- Beats at or below 40 % of normal QRS height could be missed. A search-back step now recovers beats down to 30 %.
- Noise with no beats produced detections. A minimum energy now applies.
- The validation covered only 59 to 78 beats per minute. It now covers 48 to 180.

## Remaining limits

Beats at 20 % of normal height are still missed. Arrhythmia, lead inversion and real recordings are outside the model.
