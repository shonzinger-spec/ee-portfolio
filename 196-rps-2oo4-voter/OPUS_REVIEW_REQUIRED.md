# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The timestamp arithmetic, clock rollover, channel masks and integer widths are correct. Problems corrected:

- **Two real alarms could cancel each other.** Channels above the limit but further apart than the allowed spread were discarded as faulty, so readings of 850 and 1000 with a limit of 800 did not trip. Every valid, fresh channel now votes, and disagreement only raises a fault flag.
- A reset held down cleared a trip as soon as readings recovered. A reset now needs a new press.
- The voter started in the untripped state. It now starts tripped.
- A later configuration error overwrote the first trip time.
- Seven of eight planted faults passed the tests. The tests now cover every combination of seven signal levels, and the gate catches twelve mutants.

## Remaining limits

One bad channel can now supply one of the two votes needed, so spurious trips are more likely than before. Two failed-high channels will trip the system. No timing, hardware or standards claim is made.
