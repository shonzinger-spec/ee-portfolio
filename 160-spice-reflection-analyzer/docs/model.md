# Wave decomposition and rolling metric

At the reference plane, with port current `I` defined positive into the device under test and a real reference impedance `Z0`, the voltage waves are:

`V_inc = (V + Z0 I)/2`

`V_ref = (V - Z0 I)/2`

The pointwise complex ratio is poorly conditioned near zero crossings. The tool forms analytic signals with a Hilbert transform and estimates a local complex coefficient over a sample window:

`Γ_roll = Σ(V_ref,a · conj(V_inc,a)) / Σ(|V_inc,a|²)`.

Windows below the configured incident RMS floor are marked unavailable. For `|Γ| < 1`, `VSWR = (1 + |Γ|)/(1 - |Γ|)`; `|Γ| >= 1` is reported as unbounded. Threshold intervals use the sampled rolling metric, so their endpoints are limited by the time grid and window width.

The converter accepts ngspice `wrdata` exported with a single time scale, voltage at the reference-plane node, and current from a zero-volt series sense source oriented into the DUT. Irregular adaptive transient points are linearly resampled at their median time interval.

## Claim boundary

This is a one-plane wave decomposition. It does not de-embed fixture parasitics, estimate a spatial location, model a frequency-dependent reference impedance, or separate multiple overlapping echoes. Reflections can interact with the source and other discontinuities. The demo is simulated and its metric is not a calibrated TDR/VNA measurement.
