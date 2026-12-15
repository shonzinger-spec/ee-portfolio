# Model description

The depot uses a nodal DC conductance network. A 1D running-rail ladder has longitudinal resistance and two terminal return stations connected to remote earth through finite resistors. Moving trains inject signed current at their nearest rail node. Each rail node leaks through a lumped concrete resistance into two longitudinal reinforcement bars. Cross ties join those bars into a mesh; the bars exchange current with the soil grid and connect to modeled grounding rods at the return stations.

The soil is a uniform 2D finite-volume resistor sheet. Longitudinal and lateral neighbor resistances use the configured soil resistivity and effective depth. Each soil control volume has a weak shunt to the remote-earth reference. The complete sparse conductance matrix is solved independently at each time sample. Rail leakage is computed from rail-to-mesh voltage difference; the signed reinforcement-to-soil current is shown as an outward-current exposure proxy. Nodal current conservation is checked by comparing train injection, station return and rail leakage.

## Limitations

This reduced-order model is not a 3D soil finite-element solution. It omits time-varying electrochemistry, polarization, coatings, buried pipeline geometry, rail bonds and insulation faults, detailed multi-track traction circuits, depot-specific bonding practices, nonlinear voltage-limiting devices, and validation against site measurements. Ground-return shunts and resistivities dominate the results and require site measurements for real use. Positive rebar current is an electrical exposure proxy; it does not directly yield corrosion rate or material loss.
