# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The line constants, travel times and location equation are correct. Problems corrected:

- **It could not say "no fault".** Noise alone gave a location, and weak faults were placed tens of kilometers away. A pulse must now stand six times above the noise at both terminals; otherwise the result is "not located" with a reason.
- **It took the largest pulse, not the first,** although the README said it used the first. A slightly larger echo moved a fault at 60 km to 0 km. It now takes the first pulse above the noise.
- **Fault current was overstated.** The line's own impedance and the split between two directions were ignored: 2 times too high at 12 kΩ and 42 times at 10 Ω.
- **Echoes were missing** from the simulated records, although the README described them. Reflections from the terminals and the fault are now included.
- A record too short to hold the pulse, a location off the line, and missing settings were accepted.
- Eight of ten planted faults passed the tests. The gate now catches eighteen.

## Remaining limits

**The answer depends on the assumed wave speed.** Each 1% of speed error moves it by 1% of the distance from the middle of the line, up to 1 km here. The result now reports this. The pulse shape is an assumption, losses do not vary with frequency, and only the first few echoes are modeled. At 12 kΩ, 500 simulated records gave a typical error of 15 m and a largest error of 61 m. Faults of about 50 kΩ and above are not found at this noise level. None of this shows accuracy on a real line.
