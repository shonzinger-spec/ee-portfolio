# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The heat balance and the resistance of a via sleeve were correct. Problems corrected:

- **The example forced the vias away from the hot chip.** They had to be 8 mm apart, so most of them sat where they did little. Eight vias gave 170 °C, while eight under the chip give 156 °C in the same model. Vias may now be 1 mm apart.
- **The grid was too coarse.** With 4 mm cells the first via helped 15 °C, with finer cells about 11 °C. Cells are now 1 mm. Halving them changes the results by less than 2.5 °C.
- **Vias skipped the inner copper layer.** A plated hole touches every layer it passes, and now does so in the model.
- **The search only added vias and never moved one.** It can now move them. It is compared with an ordinary even grid and, on a small board, with every possible pattern.
- A via count that was not a whole number crashed the program.
- Tests caught one of ten planted faults. The gate now catches twenty.

## Remaining limits

The search is not proof of the best pattern. On the small test board it found the best one when vias could be neighbors, and missed it by about one degree when they had to be further apart.

The chip is a patch of even heat with a fixed resistance. Solder, a copper slug, filled vias and thermal reliefs are not modeled. Nothing was compared with a measured board.
