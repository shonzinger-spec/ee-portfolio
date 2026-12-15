# Model and assumptions

The primary state is the voltage increment on each of `N` multiplier capacitors. A sinusoidal fundamental-equivalent secondary drive runs at the switching frequency. During each half-cycle, alternating stage groups are enabled once the previous stage has reached a readiness threshold. An enabled stage approaches a target of `2 Vsecondary_peak - 2 Vdiode` through an explicit RC increment; each stage also loses charge according to the output load and its position in the stack. The output is the sum of stage states.

The bus source is a Thevenin resistance. At each time step, modeled input current is derived from output power and the assumed conversion efficiency; bus sag then scales the secondary fundamental and therefore the charge target. This update is an engineering demonstration, not a converged electrical-network solution.

Default values (28 V bus, transformer-equivalent gain 1.9×0.98, 25 kHz, ten stages, 100 µF per stage, 0.65 V diode drop, 50 mA load, 82% conversion efficiency) are illustrative. Diodes are ideal switches with a constant drop; no reverse recovery, capacitor ESR/ESL, winding resistance/inductance, leakage, control loop, plasma dynamics, or grid capacitance is modeled. The output is not regulated to an exact setpoint; it approaches the stage target under the configured loading.

Sampling is every 40 integration steps (half a switching period) by default. The reported peak-to-peak ripple therefore describes this sampled reduced-order output trace and must not be interpreted as a switching-ripple prediction for hardware.
