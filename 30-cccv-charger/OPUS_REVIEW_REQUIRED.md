# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The inner current loop, current limit and charge counting are correct. Problems corrected:

- **Charging never ended.** The cell was held at 4.2 V indefinitely. It now stops at 0.1 A (C/20) after 30 seconds.
- **Unsafe voltage settings were accepted.** At 4.35 V the model kept 1 A flowing into a full cell, and hid it by capping the state of charge at 100%. A setting above the cell's maximum is now refused and the cap is gone.
- The voltage limit was exceeded by up to 225 mV with higher cell resistance, and by 49 mV at time steps of 0.5 s or more. The blend between modes raised the loop gain. Taking the lower request removes it, and unsuitable gains and time steps are refused.
- There was no overvoltage stop.
- Eight of nine planted faults passed the tests. The gate now catches thirteen.

## Remaining limits

The cell model is a resistance and a straight-line voltage. Polarization, temperature, failed sensors and pre-charge are not modeled. The controller must be told the cell resistance. No claim is made about charging real cells.
