# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Transmitter phase continuity, timing acquisition at all 80 sample phases, frame limits and rejection of malformed input held up. Corrections:

- The phase-locked loop had no effect on any output. It is now a frequency loop, and described as one.
- Averaging per-sample angles biased the frequency estimate at large offsets in noise. At 5 dB and ±20 kHz most packets failed; summing before taking the angle fixes this.
- The validation never reached a noise level at which packets fail, and it covered 20 sample phases rather than the stated 80. It now covers both.

## Remaining limits

The frequency estimate limits sensitivity. The additive checksum can accept wrong data, including swapped bytes.
