# FSM and safety boundaries

The controller has one explicit phase register and separate synchronous two-bit lamp-state registers for the North-South and East-West approaches. The phase decoder assigns exactly one axis green at a time; `ALL_RED` assigns both red. All state and lamp registers update on the rising clock edge under synchronous reset.

Normal progression is NS green → NS yellow → all red → EW green → EW yellow → all red → NS green. An opposing emergency request moves the active green to its yellow phase, completes the all-red interval, then selects the requested axis. An emergency request for the currently green axis holds that green until release. When both requests are present at a selection point, NS has deterministic priority; the opposite request is served after the current emergency green releases and clears yellow/all-red.

Timer parameters are clock-cycle counts. The testbench shortens them for simulation; actual values depend on the clock, intersection geometry, local requirements, and qualified traffic engineering. This block has no pedestrian phases, sensors, conflict monitoring, watchdog, fault detection, flashing mode, deployment IO, or certified safety architecture. Simulation does not establish roadway safety.

## Opus review required

Review every transition, request timing during yellow/all-red, simultaneous-request priority, distinct lamp registers, and green/yellow interlock. Confirm the mutant that forces a conflicting green is caught. Do not treat this educational block as field-ready.
