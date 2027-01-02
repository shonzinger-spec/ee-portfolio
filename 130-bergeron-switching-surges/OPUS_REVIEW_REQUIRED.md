# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The wave calculation was correct. It matches the sum of all echoes at every moment, and the exact AC solution after a long time. The example waveforms are unchanged. What changed:

- **A recording that ended too early gave a made-up arrival time and 0 kV.** It is now refused.
- **Peaks could not be judged,** because they were not compared with the normal voltage. They are now also given as multiples of it, for each phase.
- **The closing angle hardly matters for the highest peak, and this was not said.** With three phases closing together, one of them is always near its crest: the highest peak is 1.86 to 1.87 times normal at every angle. A new study shows this, and two measures that do help: a resistor that is inserted at first, and closing each phase near its own zero.
- The voltage at the sending end of the line is now calculated too.
- All ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The line has no losses, and its phases do not influence each other. Real lines damp the surge and couple the phases. A line that is switched on again while still charged can give much higher peaks; this is not modeled. Nor are surge arresters, transformers, and the natural scatter of breaker closing times. Peaks here are not design values for insulation.
