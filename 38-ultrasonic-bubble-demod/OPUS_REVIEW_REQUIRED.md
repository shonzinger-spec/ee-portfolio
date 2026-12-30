# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The I/Q demodulation, sign convention and phase wrapping are correct. Problems corrected:

- **Air in the line at start-up never alarmed.** The detector learned it as normal, and a later bubble was then missed too. The baseline must now match a known fluid level.
- **A dead or missing signal never alarmed.** NaN readings and a silent sensor from the start both counted as normal.
- Two microseconds of interference caused an alarm. Decisions now need 0.5 ms.
- A steady drift of 5% across the record caused alarms. The reference now follows slow drift, with a fixed limit it cannot move.
- Alarms were dated from the first suspect sample, before the alarm could have sounded.
- Six of eight planted faults passed the tests. The gate now catches fifteen.

## Remaining limits

Changes below 5% and 0.1 rad are missed. The fluid level must be measured for each installation. Carrier and sample clocks are assumed locked. Air volume, latching and real tubing are not modeled. No medical-device claim is made.
