# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The average voltage of an unbalanced supply and the line-current equation were correct. Problems corrected:

- **A 9% voltage loss stopped all power, which was a fault of the model.** The receiving end never reacted. Real links have a second controller there, which lowers its voltage and takes over the current. With it, the same disturbance now leaves 1,620 of 1,800 MW.
- **Recovery was described but never happened,** because the disturbance did not end. It now lasts from 1.0 to 2.5 s, and the time to recover is reported.
- **The simulation started unsettled.** The current shot up to 4.9 kA, and this was reported as the maximum. It now starts in balance.
- **Nothing limited the current.** A request for too much power drove it to 17 kA. The current order now has a limit, which falls when the voltage collapses, and a power that the link cannot carry is refused.
- The voltage lost during commutation was a constant. It now grows with the current, at both ends.
- Power was reported only at the sending end. Received power is now shown as well.
- Seven of ten planted faults passed the tests. The gate now catches twenty-one.

## Remaining limits

This is an average model with invented ratings and controller settings. Single valves, harmonics and filters are left out. So is commutation failure, which is the most common disturbance of a real receiving end. The ripple caused by an unbalanced supply is only estimated by a formula. Both AC networks are ideal sources, so nothing can be said about weak networks. The results have not been compared with a detailed simulator.
