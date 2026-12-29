# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The droop curve, capability circle, regulator wiring and sign of reactive power are correct. Problems corrected:

- The scenario left the controller idle in daylight, and it moved the lowest voltage by at most 0.0004 pu. The feeder now needs correction at midday and in the evening, and results are shown with and without control.
- Each hour made one correction based on a voltage that included the previous hour's correction. The loop now repeats until voltage and reactive power agree.
- The controller assumed solar output in weak light that OpenDSS had cut off.
- The test limits would have passed with no controller.

DSS_REVIEW.md records the earlier check of the original scenario.

## Remaining limits

The feeder and profiles are synthetic. The loads are constant power, and each hour is a separate steady state.
