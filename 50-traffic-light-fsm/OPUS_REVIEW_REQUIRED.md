# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The normal sequence, tie priority and green interlock are correct. Problems corrected:

- **Reset could turn one road green the moment the other lost its green**, with no yellow and no all-red time. Reset now shows red on both and clears the junction first.
- **Realistic timings froze the lights.** The 16-bit timer never reached settings above 65,535 ticks, about 1.3 ms at 50 MHz. Zero-length yellow or all-red settings froze it too.
- **A stuck emergency input blocked the other road forever**, including a real emergency there. Long requests are now released.
- An emergency could end a green after two ticks. There is now a minimum green.
- An unknown lamp code turned an approach dark. It now shows red, and a disagreement between lamps and state is a latched fault.
- The emergency inputs had no synchronizers.
- Three of eight planted faults passed the testbench. The gate now catches twenty-three.

## Remaining limits

Lamp currents, vehicle detection, pedestrians, flashing operation and a watchdog are not included. The design detects one upset register, not a failure of the shared clock or reset. Interval values are for demonstration. No claim is made about use on a road.
