# Model definition and limits

## Circuit

The generated deck uses three sinusoidal line-to-line voltage sources arranged as a delta primary equivalent, three 500-turn primary `lcouple` windings, three generic XSPICE mode-2 hysteresis cores, and 10.04-turn secondary windings feeding balanced resistive wye loads. The nominal is 2.5 MVA, 13.8 kV line-to-line, 480 V line-to-line, and 60 Hz. The corresponding primary line rating is 104.59 A; delta winding rating is 60.39 A. Core area (0.069 m²), path length (2.6 m), H/B arrays, flux limits, 4 Ω source resistance per modeled phase, 2 mH leakage, and load resistance are illustrative assumptions.

The core model is ngspice XSPICE `core(mode=2)` with generic hysteresis parameters. It is not a Chan-model implementation and has not been fitted to a real transformer's open-circuit, short-circuit, or remanence data. The three residual-state proxy settings change the preconditioning disconnect instant before re-energization. They do not set a known residual flux in tesla or per unit. The switching schedule and core initialization need expert review before treating the sweep as a valid remanence study.

## Reported quantities

- Peak primary delta-winding current is the largest absolute `i(VAB/VBC/VCA)` during the simulated post-closure interval; per-unit uses the 60.39 A winding rating.
- Source-side voltage sag proxy is the lowest one-cycle RMS across the three measured modeled primary winding terminal voltages, relative to 13.8 kV nominal. It is not a downstream facility voltage or a short-circuit study.
- `sag_heatmap.svg` visualizes the CSV values. It does not add physical validation.

## Observed limitation

In the installed ngspice 47 run, the 36 generated cases completed and produced finite CSVs. However, current and sag values were invariant across the three residual-state proxy settings and reduced to two values over all 12 closure angles. That degeneracy means the present generic core and switching setup is not resolving the intended physical sensitivities. The numbers are retained for reproducibility but must not be presented as accurate transformer inrush or voltage-sag predictions. The next review should determine whether to revise the XSPICE model initialization/topology or replace it with a calibrated nonlinear magnetic model before using the map.

## References

- ngspice manual, XSPICE magnetic core and coupled winding models: https://ngspice.sourceforge.io/docs/ngspice-45-manual.pdf (section “Core model” and `lcouple`).
- Chan, J. H. et al., “Nonlinear Transformer Model for Circuit Simulation”: https://ltwiki.org/files/adventures_with_analog/magnetics/Nonlinear_Transformer_Model_for_Circuit_Simulation.pdf. This paper motivates the requested comparison; this implementation does not claim to reproduce it.
