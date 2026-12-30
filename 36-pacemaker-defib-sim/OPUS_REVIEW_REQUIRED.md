# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Clamp polarity, stored energy and the measured columns are correct. Problems corrected:

- **The spark gap was modeled as a clamp.** It held the surge at 650 to 779 V for the whole discharge. A gap collapses to a low arc voltage once it fires. It now fires, holds an arc and goes out.
- The README implied that the gap sets the amplifier voltage. Removing it changes the peak by 0.01 V. Its job here is to keep 4 kV off the isolation resistor, which is now stated and tested.
- The single test passed with the gap removed, with either clamp stage removed, with a 40 V surge and with the isolation resistor at 1 Ω. Its 360 J check did not use the circuit. The energy is now integrated from the simulated waveforms, and the gate catches twelve planted faults.
- Only positive surges were tested. Both polarities are now run and must match.

## Remaining limits

The gap has no firing delay, so the real peak at the surge node would be higher. Arc values are assumed. Component ratings, heating, inductance and real defibrillator waveforms are not modeled. No medical-device claim is made.
