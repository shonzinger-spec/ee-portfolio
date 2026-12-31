# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The old model was a set of independent charging equations that did not behave like the circuit it described. It has been replaced by a switched simulation of the real topology: two capacitors and two diodes per stage. Problems corrected:

- **Switching frequency had no effect.** Cutting it to a fifth changed the output by 0.1 V, where the published formula gives about 57 V for that design. The drop under load now follows the formula within 12% from 12.5 to 50 kHz.
- **Energy came from nowhere.** Charging the capacitors never appeared at the 28 V input. Every joule is now accounted for to within 1.5%, and the start-up surge is visible: about 19 A against 2.3 A in steady state.
- **The input waveform was always sampled as it crossed zero,** so its graph was flat. The trace now records its peak, and `last_periods.csv` holds three full periods.
- **Ripple was reported as 0.05 V.** It is 5.5 V in the present design, and matches the published formula.
- A run too short to settle was still reported as settled. The summary now says.
- Eight of ten planted faults passed the tests. The gate now catches nineteen.

Two design values changed so that the output is still about 1 kV: the transformer ratio is 2.0 (was 1.9) and each capacitor is 20 µF (was 100 µF), which also settles within the 40 ms run.

## Remaining limits

Diodes have a fixed drop and resistance and switch instantly. The transformer is an ideal sine source, so resonance, leakage and its own losses are lumped into one efficiency figure. The output is not regulated, and there is no arc, short-circuit or overvoltage behavior. Nothing here describes flight hardware.
