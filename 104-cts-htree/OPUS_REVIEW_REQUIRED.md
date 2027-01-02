# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The wire delays and the search over buffers are correct. Problems corrected:

- **Extra resistance was added at every branch point without a buffer,** as if it had its own driver. Without any buffers, the program reported 224 ps of delay and 42 ps of skew; the right values are 186 and 27 ps. For the published choice the error was small: the skew was 5.65 ps, not 5.74.
- **The tree was never adjusted to even out the delays.** Branch points sat at the average position of their sinks. They are now placed where both branches take equally long, with a longer wire where that is not enough. The skew becomes zero on paper, and the tree is also slightly faster and uses less wire.
- **Zero on paper is not zero on a chip.** The program now lets every wire and buffer vary by 5% from chip to chip. The skew then stays below 5.2 ps on 19 of 20 chips, so the 1 ps target is still missed. The simple tree reaches 8.5 ps.
- Buffers could be placed on sinks, and a fractional search depth was accepted.
- Mistakes in the input file gave confusing errors.
- All ten planted faults passed the tests. The gate now catches twenty-two. Delays are now checked against a separate circuit calculation.

## Remaining limits

The chip, wires and buffers are invented. Elmore delay is an estimate that is usually too high. Variation is independent for each part; on real chips, neighbors vary together, which helps. Wires may cross anything, all buffers on a level are of one type, and the signal's edge steepness is ignored. Nothing was compared with a commercial clock-tree tool.
