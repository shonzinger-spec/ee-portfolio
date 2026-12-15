# Thermal network and optimization

The mesh contains three in-plane copper spreader layers. Neighboring nodes within a copper plane are linked with conductance `G_xy = k_Cu t_Cu Δy/Δx` (and the analogous y-direction term). Nodes in adjacent copper layers are coupled through a homogenized FR-4 path `G_z = k_FR4 Δx Δy / Δz`. A via adds a direct top-to-bottom copper-barrel conductance in parallel with the substrate paths:

`G_via = k_Cu A_annulus / L_board`, where `A_annulus = π/4 ((d_drill + 2 t_plate)^2 - d_drill^2)`.

Each mesh node has an ambient boundary conductance for top convection or bottom chassis contact. A uniform component heat load is distributed across a square top-pad footprint. The sparse linear system is the nodal steady-state heat balance. The junction proxy is the maximum top-pad mesh temperature plus `P × R_junction-to-pad`.

The optimizer uses deterministic greedy forward selection. At each step, it evaluates every remaining candidate that satisfies the minimum via spacing, selects the via producing the lowest junction proxy, and stops at the budget or when no sites remain. This is a local heuristic, not a global proof of optimality.

## Limits

This reduced mesh omits package geometry, copper pours and plane cutouts, solder, via fill, anisotropy, temperature-dependent properties, contact nonuniformity, transient heat capacity, radiation, detailed air flow, and manufactured geometry. The bottom chassis coupling is a user-specified uniform boundary coefficient. Results are illustrative steady-state screening outputs, not validated junction temperatures, thermal design limits, or sign-off evidence. Manufacturer via plating can differ from nominal copper thickness; use measured fabrication data when estimating a real board.
