# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The arithmetic, forwarding, pause after a load, and branch handling are correct. Problems corrected:

- **The instruction after HALT still ran.** It could change a register or memory after the program should have stopped. In 2,000 random programs, 955 ended with a wrong result. Nothing after HALT now enters the processor, and all match.
- **Only one fixed program was tested.** A thousand random programs now run on the processor and on a simple one-instruction-at-a-time model. Registers, memory, and the number of clocks, pauses and taken branches must all agree.
- **The programming port was never used in a test.** Programs are now loaded through it.
- The documents did not say what unused codes do, and no synthesis tool had been used. Codes A to E do nothing, and the design synthesizes in Yosys.
- Five of ten planted faults passed the tests. The gate now catches twenty-one.

## Remaining limits

Both memories are read without a clock, so Yosys builds them from 6,144 flip-flops instead of memory blocks. A practical version would need clocked memories and another pipeline stage. Timing was not analyzed, and nothing ran on real hardware. There are no interrupts, calls, or shifts. Changing program memory while the processor runs is not tested.
