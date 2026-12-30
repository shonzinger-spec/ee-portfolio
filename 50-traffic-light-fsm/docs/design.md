# FSM and safety boundaries

The controller has one phase register and separate two-bit lamp registers for the North-South and East-West approaches. All update on the rising clock edge under synchronous reset. The emergency inputs pass through two-stage synchronizers.

Reset goes to `START`: both approaches red for `START_RED_TICKS`, because the lamps may have been in any state. Normal progression is then NS green → NS yellow → all red → EW green → EW yellow → all red → NS green.

An opposing emergency request ends a green once `MIN_GREEN_TICKS` have been shown, then passes through yellow and all red. A request for the green axis holds it until release. NS wins when both are waiting at a selection point; an emergency green that is already showing is completed first. A request held for `EMERGENCY_MAX_TICKS` raises `stuck_ns` or `stuck_ew` and is ignored until it goes low, so it cannot block the other road.

The lamp registers must always match the phase. Any difference, or an unknown phase, turns both approaches red in the same clock, latches `lamp_fault` and holds red until reset. This detects one upset register. It does not check the lamps themselves.

Timers are 32 bits by default, so at 50 MHz they reach 85 seconds. Set `TIMER_WIDTH` for longer times or faster clocks. Lengths below one tick are treated as one.

Timer parameters are clock-cycle counts. The testbench shortens them for simulation; actual values depend on the clock, intersection geometry, local requirements, and qualified traffic engineering. This block has no pedestrian phases, sensors, monitoring of real lamp currents, watchdog, flashing mode, deployment IO, or certified safety architecture. Simulation does not establish roadway safety.
