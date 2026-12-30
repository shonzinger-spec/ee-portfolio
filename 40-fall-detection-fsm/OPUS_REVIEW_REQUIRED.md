# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Units, jerk scaling at 50 Hz, state order and the disclosed device-drop false alarm are correct. Problems corrected:

- **A near fall followed by lying down later raised an alarm**, after 58 seconds in one test and ten minutes in another. The README described time limits, but there were none. Impact, stillness and recovery now have limits.
- **One missing reading in the first second hid every later fall**, because the posture reference became NaN. A missing reading every 1.2 s also prevented the alarm.
- The posture reference was fixed at switch-on, so a device that was lying flat at first missed a fall.
- A change of 0.4 g between two samples counted as an impact, so a small hop did.
- A single twitch restarted the stillness timer.
- None of nine planted faults in the detection rules was caught by the tests. The gate now catches seventeen.

## Remaining limits

All data is synthetic. Falls without a low-g phase, falls that end within 45° of the earlier posture, and a lost impact sample are missed. A dropped device still looks like a fall. No medical or emergency-response claim is made.
