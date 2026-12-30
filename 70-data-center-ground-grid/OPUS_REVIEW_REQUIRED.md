# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The tolerable-voltage and Sverak resistance equations reproduce their hand-worked values. Problems corrected:

- **Invalid settings looked safe.** An infinite or missing fault current gave a danger ratio of zero. Every setting must now be finite, and fault duration must be 0.03 to 3 s.
- **The step voltage could vanish.** With a map spacing of 2 m it read 0 V instead of 3,840 V. Steps are now taken 1 m away in eight directions whatever the spacing.
- **The worst places were not examined.** The map ended at the grid edge. It now extends 2 m past it, and touch voltage covers everything within a 1 m reach. The highest touch voltage is 19,899 V off a corner; the old map reported 17,868 V.
- **The rods were bunched along one edge**, and large counts fell outside the grid. They are now spaced around the perimeter and modeled along their depth.
- The surface-layer factor used an average of deep and shallow soil. It now uses the soil directly under the surface layer.
- Two unused settings (rod and conductor diameter) were removed.
- Ten of twelve planted faults passed the tests. The gate now catches eighteen.

## Remaining limits

Current is assumed equal along every conductor. A real grid sends more current out at its edges and corners, so real edge voltages differ. The surface map and the grid voltage come from different approximations: at 55 of 1,575 map points the surface estimate exceeded the grid voltage and was limited to it. Layered soil is averaged. The equations were checked against published example values, not against the text of the standard. This tool must not be used to design, approve or build a grounding grid.
