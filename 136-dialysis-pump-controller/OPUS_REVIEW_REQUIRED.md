# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Initialization, first-fault latching, tick arithmetic and same-step shutdown are correct. Problems corrected:

- **Reset could skip its 500 ms wait.** Two healthy frames 10 s apart were enough. A missed step now restarts the period.
- A reset input held since before a fault cleared it. A new press is now needed.
- A run switch already on at power-up started the pump. A new request is now needed.
- Eight of ten planted faults passed the tests, including ignored high pressure and an ignored watchdog. The gate now catches twenty mutants.

## Remaining limits

Sensor age is reported by the caller, so a sensor repeating an old value is not detected. There is no actuator feedback. No timing, MISRA or medical claim is made.
