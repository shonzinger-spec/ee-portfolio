# Independent Opus review required — Prompt 186

Status: implementation and local verification complete; **not yet reviewed by Opus**.

Please independently inspect the model and evidence before treating this project as finished for engineering use:

- Validate SPICE sign conventions, branch topology, delta-wye reduction, turns ratio, rated-current base, reflected tap loads, and primary-referred feeder R/L units.
- Check that the integrated winding voltage and residual-flux initial conditions have consistent units and signs.
- Assess the smooth saturation law, numerical knee smoothing, first-order rate-dependent hysteresis proxy, and whether the parameter values support any claimed inrush magnitude.
- Inspect Ngspice convergence settings, finite switch ramp/resistance, transient time-step behavior, trace parsing, uniform resampling, and one-cycle RMS window alignment.
- Re-run tests and the six-angle sweep. Confirm that lower saturated inductance raises modeled inrush, zero residual flux changes the waveform, and higher feeder impedance increases modeled tap sag.
- Review all scope limitations. The outputs are synthetic equivalent-model evidence, not a coupled-transformer EMT validation, site prediction, compliance result, or hardware measurement.

Do not mark this review complete until the independent review and any corrections are recorded.
