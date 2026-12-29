# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Five defects were corrected:

- Standard frames lacked r0 and extended frames lacked r1 and r0, which also changed the CRC and the length.
- Frame times were rounded to whole milliseconds.
- Contention compared identifiers as numbers, so mixed standard and extended traffic could pick the wrong winner.
- Frames were discarded after three lost arbitrations.
- An injected error was lost when its frame first lost arbitration.

The tests now decode every field with a separate destuffing routine and check the CRC by polynomial division.

## Remaining limits

The omissions in the README still apply. The encoder was checked against the frame format, not against a real controller or a captured frame.
