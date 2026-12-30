# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The curve constants match the commonly published C37.112 values. The current scaling, pickup margin and optimizer are correct, and a separate search chose the same settings. Problems corrected:

- The margin falls below 0.30 s above about 6,130 A, but the chart ran to 10,000 A without saying so. The limit is now calculated, plotted and tested.
- Faults just above pickup were accepted, giving a 44 s trip with a 340 s backup in one trial. Both relays must now see at least 1.5 times pickup.
- The optimizer assumed time dials were listed in ascending order.
- Non-finite inputs were accepted.
- Five of six planted faults passed the tests. The gate now catches eleven mutants.
- The C37.112 link had a misleading address.

## Remaining limits

The licensed standard was not consulted. The study covers three fault currents, one curve family and two relays. It omits current-transformer saturation, relay tolerance, breaker time and reset behaviour.
