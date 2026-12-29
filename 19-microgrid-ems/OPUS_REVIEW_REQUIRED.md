# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The formulation, units, startup logic, battery losses and end condition are correct. A separate dynamic program gave the same cost to within one millionth of a dollar. Problems corrected:

- The tests did not notice a missing start cost, hourly cost or battery wear cost. They now compare the cost with the dynamic program, and the gate catches eleven mutants.
- Non-finite settings were accepted and failed later inside the solver.
- The solver could stop within 0.01 % of the optimum. It now runs to zero gap. The published dispatch did not change.

## Remaining limits

Profiles and prices are illustrative and known in advance. Other omissions are listed in the README.
