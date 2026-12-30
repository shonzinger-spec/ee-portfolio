# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The synchronizers, filter and sticky fault are correct. Problems corrected:

- **It could show the section clear with a train inside.** An axle was counted as soon as the second sensor came on, so a wheel that rolled onto the exit sensors and back was counted as having left. Axles are now counted only after a complete passage.
- **A reset with a train inside showed the section clear.** Lockout now holds after reset until a new `section_verified_clear` press with everything idle.
- **It locked up after 255 axles in total**, even if the section emptied each time. The totals now wrap.
- An axle entering at the same moment as another left caused a false fault.
- Two failed entry sensors went unnoticed. There is now a health input for each sensor, and a single sensor pulsing alone is a fault.
- A corrupted occupancy count is now caught by comparing it with the totals.
- Nine of twelve planted faults passed the testbench. The gate now catches twenty-six.

## Remaining limits

Sensors that fail without reporting it can still miss a train. The verification input is trusted. There is no redundancy, and no claim under IEC 62425 or any other railway standard.
