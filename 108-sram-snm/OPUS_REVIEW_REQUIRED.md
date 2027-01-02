# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The hold and read margins were correct: disturbing the simulated cell until it flips gives the same values to within 0.1 mV. Problems corrected:

- **There was no margin for writing.** The program only said whether a write worked. It now reports how far the bit line may stay above zero and still flip the cell. A time simulation agrees to within 0.1 mV.
- **All cells were assumed identical.** Real memories fail because transistors differ slightly. The program now simulates 300 cells with random threshold differences and shows the spread of each margin.
- **A supply too low to run the cell was accepted.** It must now exceed both threshold voltages together.
- Missing settings were accepted.
- Nine of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The transistors follow simple square-law equations with invented values. They have no leakage, so behavior at low supply voltage is not represented. The results have not been compared with a detailed circuit simulation of a real cell. The distance to failure assumes that margins are normally distributed, and 300 cells cannot prove that far into the tail.
