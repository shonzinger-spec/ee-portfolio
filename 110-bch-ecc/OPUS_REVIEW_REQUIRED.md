# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The decoder is correct. For each of the 32,768 possible received words it gives the message whose code word is nearest, or reports that none is within two errors. What changed:

- **Three errors can pass unnoticed, and this was not stated clearly.** Of the 455 ways to flip three bits, 180 (40%) give a wrong message without a warning. That is a property of this code, not a fault in the circuit. It is now measured and stated.
- **There was no encoder circuit.** It existed only inside the test. It is now a module of its own, and the test checks it separately.
- **The tests covered 248 received words.** They now cover all 32,768, the check values and the encoder.
- Two pieces of decoder logic that could never act were removed.
- Six of ten planted faults passed the tests, though at least three of them could not change any result. The gate now catches sixteen.

## Remaining limits

Both circuits are purely combinational, with no clock, pipeline or flash interface. They pass a general synthesis check without problems, but timing and size on a real chip have not been measured. Messages that need protection against three or more errors need a stronger code or an extra checksum.
