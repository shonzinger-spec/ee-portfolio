# Heat network and via search

The board is divided into square cells on each copper layer. Heat flows

- along a copper layer, with `k_Cu t_Cu` between neighboring cells;
- through the board between neighboring layers, with `k_FR4 a² (n−1)/L` for cell width `a`, `n` layers and thickness `L`;
- through a via between neighboring layers, with `k_Cu A (n−1)/L`, where `A = π/4((d + 2t)² − d²)` is the copper sleeve;
- to the surroundings, with `h a²` on the top and on the bottom.

The chip's heat enters evenly over its pad. The estimated chip temperature is the hottest pad cell plus power times the chip's own resistance.

## Search

Adding or removing a via changes only a few conductances. The new temperatures follow exactly from a small correction (Woodbury formula), so thousands of patterns can be tried. The tests compare this with the full solution.

For each number of vias the search adds the best further via, then moves single vias while that helps. Looking only at the hottest cell gets stuck, so it first uses a smooth score that also counts the next hottest cells. Finally it goes back down from the largest number, leaving out one via at a time, and keeps whichever pattern is better.

## Limits

A via heats one whole cell, so detail smaller than a cell is lost. Solder, a copper slug under the chip, filled vias, cut-outs in the copper, radiation, warm-up and temperature-dependent properties are left out. Cooling is a fixed number per area. This is not a thermal design check.
