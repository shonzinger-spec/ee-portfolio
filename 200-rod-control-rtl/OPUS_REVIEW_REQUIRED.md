# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Fault latching, per-channel isolation, indexing and asynchronous reset are correct, and the design synthesizes without latches. Problems corrected:

- **A normal command change could disable all four channels.** An echo arriving one clock late was compared with the new command. Echoes are now ignored for a settling time.
- **A channel that never answered was never flagged.** It stayed enabled for as long as it was simulated. Each channel now needs a correct echo within a time limit.
- **All channels shared one command register.** Corrupting it sent the wrong command everywhere with matching echoes and no fault. Each channel now has its own copy, the copies are voted, and attributes stop the synthesizer from merging them.
- The default current limit was the largest possible value, so overcurrent could never be detected.
- An output already on before the first command was ignored.
- An unknown echo or current value in simulation was treated as healthy.
- The testbench missed four of the faults planted during the review. The gate now catches twenty-two.

## Remaining limits

The command input, clock, reset and voter are shared. Two copies wrong at once can defeat the vote. Reset release is not synchronized here. Yosys was checked for iCE40 only; other tools and timing were not. No nuclear or safety qualification is claimed.
