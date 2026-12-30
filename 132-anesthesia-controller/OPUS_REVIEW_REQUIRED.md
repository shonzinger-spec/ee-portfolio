# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The plant equations, controller direction, limits and integrator are correct. Problems corrected:

- **A late monitor was not detected.** Readings were timed by arrival, so a steady 5 s delay never tripped the 0.2 s watchdog and the index fell to 42 against a target of 65. Age now counts from the measurement, with a 0.4 s limit.
- **A frozen monitor was not detected.** It drove the index to 38 before an unrelated limit stopped it. Repeated readings now latch within 0.4 s, and a new scenario shows it.
- There was no response to an index far below target. A low limit now latches.
- Readings just above 100 were rejected as invalid, so 19 of 300 nominal runs stopped by mistake. None of 200 now do.
- The risk table did not say that stopping the command lets the effect wear off. It is now listed as unmitigated.
- State columns in the trace were one sample ahead of the index beside them.

## Remaining limits

A zero command is not a safe state for a real patient. The frozen-reading test relies on noise and would not suit a smoothed signal. All limits are arbitrary. Nothing here is clinical.
