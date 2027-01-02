# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The capacitance calculation was within about 1% for the drawing it was given. Problems corrected:

- **The circuit file left out the wires' resistance.** At this size it is about 143 Ω per mm, and matters more than inductance up to some 50 GHz. Without it, a simulated edge arrives too early and overshoots. The file now includes it.
- **The circuit file had no far end.** Only the near ends of the wires had pins, so nothing could be connected at the other side. It now has both, and is a chain of ten sections instead of one.
- **The grounded box around the example was too small.** It changed one wire's capacitance by about 20%. The example box is now three times larger. `sensitivity.csv` shows what a finer grid and a larger box change, and the program warns when it is more than 5%.
- The boundary between two insulating layers was half a grid cell off.
- Mistakes in the input file gave confusing errors.
- All ten planted faults passed the tests. The gate now catches twenty-one. Results are now compared with exact formulas.

## Remaining limits

The grid makes capacitances about 1 to 2% too high, mostly at the wire corners. Resistance is calculated for bulk copper; real wires this narrow have more, and it also depends on temperature. There is no skin effect or loss in the insulation. Nothing was compared with measurements or a commercial tool.
