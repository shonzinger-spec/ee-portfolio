# Method and model assumptions

## Bergeron traveling waves

The lossless line is represented by its surge impedance `Zc` and one-way travel delay `tau = length / propagation_speed`. The discrete time step must divide `tau` exactly. The source/line and load/line boundaries use voltage-wave reflection coefficients:

- `Gamma_source = (R_source - Zc) / (R_source + Zc)`
- `Gamma_load = (R_load - Zc) / (R_load + Zc)`; an open end uses `Gamma_load = +1`.

For each phase, the source launches `a = E*Zc/(R_source+Zc) + Gamma_source*b_return`. Before its breaker pole closes, the source end is open and sends everything back. While an insertion resistor is in use, it is added to `R_source` in both terms. The arriving load voltage is incident plus reflected wave. Histories shift by `tau` each way, so a source reflection returns after `2*tau`. The breaker closes at a configured sample. A three-phase, 500 kV line-line RMS sinusoidal source is modeled as independent phase sources separated by 120°; close angle sets the instantaneous source phase at closure. `pole_delay_s` closes single phases later. Peaks are also given per unit: 1 is the normal peak to ground, 408 kV.

The default line is 300 km with 300,000 km/s propagation speed (1 ms one-way delay), 300 ohm surge impedance, a 20 ohm Thevenin source, and an open remote end. The line is lossless; each phase is uncoupled. This setup is useful for seeing wave timing and first-arrival sensitivity to switching angle, not for predicting a real line.

## Excluded physics

No frequency-dependent line parameters, conductor/ground losses, mutual phase coupling, ground-return modes, corona, nonlinear arresters, transformer saturation, trapped charge, random breaker pole scatter, restrikes, statistical switching studies, source network dynamics, or insulation coordination are included. A real switching-surge study requires detailed line data, switching-device behavior, operating scenarios, and validated EMT software/modeling. Peak values in the examples are synthetic and not equipment withstand criteria.
