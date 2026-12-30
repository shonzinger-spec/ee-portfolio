# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The OR vote and latch were correct. Problems corrected:

- **Clean self-test results caused a permanent trip.** Passing `{"A": []}` latched a trip with no reason and blocked every reset.
- **Two dead sensors looked healthy.** Code 0 meant 0 bar, so two broken wires agreed at zero pressure and even allowed a reset. The channels now use 4–20 mA scaling and detect open and shorted loops.
- The logic powered up un-tripped, and a held acknowledgment reset it as soon as pressure fell.
- One agreeing sample erased the disagreement count, so channels that disagreed two samples in three never tripped.
- A NaN, infinite or very large disagreement setting silently disabled that check.
- The self-test was told which bit was faulty. It now examines a converter.
- The scenario named "one channel high" drove both channels high. No scenario used the reset.
- The tests passed with channel B's trip removed and with the reset pressure limit removed. The gate now catches nineteen planted faults.

## Remaining limits

The self-test runs only at startup. Common failures at a plausible pressure are not detected. Timing, output hardware and proof testing are not modeled. No IEC 61511 or 61508 claim is made.
