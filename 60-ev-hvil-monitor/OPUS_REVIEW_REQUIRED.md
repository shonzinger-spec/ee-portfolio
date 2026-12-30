# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The interval limits and rollover arithmetic are correct. Problems corrected:

- **A loop already open at power-up was never reported.** It stayed `UNQUALIFIED` indefinitely. The timeout now starts at initialization.
- **Noise could hide a cut wire.** Any single well-timed interval refreshed the timer, so one 500 us pulse every 2.9 ms kept the state `HEALTHY` for as long as it was simulated. With random noise at 5,000 edges per second, about 24% of 10,000 cut wires were not reported at 10 ms. Three good intervals in a row are now needed, and eight to clear a break; none of the 10,000 are missed at any of the five rates tested.
- **A poll time read just before an edge caused a false break.** It is now ignored.
- Configurations with an unusable timeout or an overflowing window were accepted.
- The noise test started after the break had already been reported, and six planted faults passed the tests. The gate now catches fifteen.
- The demo contained no noise, although the README described some. It now includes a glitch and noise after the cut.

## Remaining limits

Noise that imitates the signal is not detected. The state clears itself after reconnection. No MCU timing or vehicle-safety claim is made.
