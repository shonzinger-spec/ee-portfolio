# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The saturation formula and the skin depth are correct. Problems corrected:

- **It never checked that the converter could deliver its power.** The example could supply 17.7 W, not the requested 20 W plus losses, and a request for 2,000 W returned the same design. The currents are now calculated from the power, input voltage and duty, and must stay below the current limit.
- **Core loss was about 700 times too high for the example,** because it used the peak flux. Only the changing part of the flux heats the core.
- **The number of wire layers was always 1,** so stacked layers never added loss. Layers are now counted from the winding width, with Dowell's formula for their AC resistance.
- **The secondary winding was left out,** both its loss and its space.
- **The air gap ignored field spreading and the core itself.** Both are now included.
- The surface area used for temperature added volumes to an area. Each core now has a stated thermal resistance.
- The list of wires was found only when run from one folder. Missing settings were accepted when not read from a file.
- Seven of twelve planted faults passed the tests. The gate now catches twenty-two.

**The example changed.** With 300 µH the ripple is too small for core loss to matter. It is now 40 µH with a 4 A limit, and the best design is 16 turns of AWG20 on the larger core.

## Remaining limits

Core, wire and material data are invented. The secondary is assumed to have the same copper area and layers as the primary, and the turns ratio is assumed to suit the duty. Core loss uses a formula for sine waves. AC resistance uses only the switching frequency, not its multiples. Leakage, heating near the gap, insulation, margins, and losses outside the transformer are left out, so the efficiency covers the transformer only. No design was built.
