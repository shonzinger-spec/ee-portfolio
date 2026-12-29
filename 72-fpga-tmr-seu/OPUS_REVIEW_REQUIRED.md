# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Pipeline latency, reset, accumulator arithmetic, the majority equation and single-fault scrubbing are correct. Problems corrected:

- **Synthesis removed the redundancy.** The three identical copies were merged into one, leaving 64 of 192 flip-flops. Attributes now keep them apart, and `scripts/check_synthesis.sh` checks it.
- The negative gate reported success when Icarus Verilog was missing. It now needs a clean baseline and a failed assertion.
- The scheduled upsets reached 7 of 16 bits, so a voter broken at bit 15 passed. A test now covers all 48 replica and bit combinations.
- The README did not say that the delay registers are never upset.

## Remaining limits

The synthesis check covers Yosys and iCE40 only. A same-bit fault in two replicas is never cleared. The voter is a single point of failure.
