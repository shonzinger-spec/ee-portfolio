# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The sample handshake, reference multiplication, signedness and widths are correct, and the design synthesizes. Problems corrected:

- **The lanes were not interleaved.** Lane B used a mirrored carrier, so the pulses started half a period apart only at 50% duty; at 75% it was a quarter period. Lane B now uses the same carrier shifted by half a period.
- **Small errors were corrected in one direction only.** Rounding down lost voltage shortfalls of up to 6% but accumulated the smallest excess. The integrators now keep 15 more fraction bits.
- **Windup.** After 5,000 samples of high bus voltage, 14,876 low samples passed before any current was requested. The integrators now stop at the output limits and the request returns on the first sample.
- **The switch could stay on.** Full duty left it open for one clock in 32,768. Duty is now limited to 95%.
- **Old samples were used forever.** Without a new sample for 65,536 clocks (two PWM periods), both lanes now shut down.
- A duty change could switch a lane twice in one period. Each lane now takes a new duty only when its period starts.
- A one-clock fault cleared itself. Faults now stay latched until `enable` is low with the fault gone.
- Eleven of thirteen planted faults passed the tests. The gate now catches twenty-five.

## Remaining limits

No power stage is modeled, so stability and the gains are untested. `fault`, `enable` and the samples must already be synchronous to `clk`; a fault pulse shorter than a clock stops the outputs but may not latch. There is no overcurrent or overvoltage trip in this block. Timing closure and hardware were not checked. The reference model in the testbench was written by the same reviewer.
