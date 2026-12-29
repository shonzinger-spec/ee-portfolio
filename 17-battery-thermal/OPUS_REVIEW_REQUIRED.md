# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Units, signs and the solver are correct. A separate fixed-step integration gave the same temperatures for both scenarios. Problems corrected:

- The tests passed with ohmic heat, polarization heat, reaction heat or cooling removed. They now compare each with a hand calculation, and a negative gate breaks ten terms.
- A start above the thermal limit never triggered the stop and reached 3,435 °C. It is now rejected.
- Discharge continued below empty. Integration now stops when the cell is empty or full.
- Non-finite parameters were accepted.
- The title mentioned degradation, which is not modelled.

## Remaining limits

The default reaction parameters do not run away even from 200 °C. The abuse case uses accelerated values. The reaction heat of 180 kJ is illustrative and high for a cell of this heat capacity.
