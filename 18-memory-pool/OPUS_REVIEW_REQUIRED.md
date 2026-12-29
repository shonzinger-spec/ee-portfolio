# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The free list, pointer checks and lock are correct. Four threads never shared a block, and a thread sanitizer reported nothing. Problems corrected:

- Padding separated the head guard from the block, so writes of one to four bytes before it went unnoticed. Both guards now touch the block.
- A damaged state word was reported as a double free.
- A new owner could read the previous owner's data. Blocks are now cleared.
- The "always first block" mutant failed by running out of blocks, not by handing one out twice as the README said. The gate now includes a mutant that does, plus eight more.
- Disabling the guards or the lock passed every test.

## Remaining limits

A corrupted free block stops further allocation. The lock can deadlock if an interrupt handler uses the pool while the main code holds it.
