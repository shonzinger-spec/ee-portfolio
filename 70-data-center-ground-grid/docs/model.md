# Method and scope

## Implemented calculations

- The 50 kg tolerable touch/step equations use the surface-layer derating factor `Cs`, fault duration (0.03 to 3 s), and 0.116 body-current constant. A 70 kg option uses 0.157. `Cs` compares the surface layer with the top soil layer.
- Grid resistance uses the uniform-soil Sverak estimate: soil resistivity multiplied by the total-length and area/depth terms. Horizontal grid length comes from equally spaced conductors; rod length is included in the total buried length input.
- Grid current is `Ifault × split_factor × decrement_factor`; GPR is estimated grid resistance times this current.
- Apparent soil resistivity and layer thickness vectors are reduced to a depth-weighted mean through grid depth plus rod length. This is an explicit engineering approximation; it is not a multilayer earth solver.
- Surface potential is a point-source Green-function screening map using effective resistivity, grid depth, and equal current per conductor length. Rods are spaced evenly around the perimeter and divided along their depth. The map extends 2 m past the grid. Touch compares this potential with scalar GPR for points within 1 m of the grid, including straight off each corner; step is the largest difference to a point 1 m away in eight directions. Surface estimates above GPR are limited to it, and the summary counts them. This is not the IEEE mesh-factor method or a numerical electrode-current solution.

The equations and factors are based on IEEE Std 80-2013. IEEE's official page describes the guide's AC substation scope and now lists 80-2013 as inactive/reserved; the current applicable edition and local requirements must be checked before engineering use. See [IEEE SA's standard page](https://standards.ieee.org/ieee/80/4089/), its [IEEE 80-2013 example pages](https://www.elecenghub.com/NewSamples/IEEE/139393446/IEEE-80-2013-2.pdf#page=7) for 50 kg touch/step values and GPR relationships, and [Electric Power Substations Engineering, grounding chapter](https://www.pce-fet.com/common/library/books/78/2784_ElectricPowerSubstationsEngineering.pdf#page=220) for the uniform-soil Sverak estimate and assumptions.

## Known limitations

The model does not solve current division among grid conductors/rods, layered-soil image impedances, mesh/step geometry factors, transferred potentials, buried metallic paths, overhead ground wires, fence exposure, fault X/R/current split networks, mutual coupling, or field measurement uncertainty. The equal-current Green-function surface map and depth-weighted resistivity reduction are intentionally not described as IEEE-compliant. The default 44.2 kV GPR and voltage map are synthetic estimates. A predicted threshold exceedance is not a design verdict, and a pass would not establish safety.
