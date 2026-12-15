# Verification checklist

- Open, matched, and near-short termination reflection coefficients match analytic values.
- The remote open end remains at zero before one-way travel time and receives twice the incident wave at first arrival.
- Closing phase angle changes the phase-A first-arrival amplitude as predicted by the source sinusoid.
- Line travel delay and breaker close instant reject misaligned time steps.
- The CLI creates summary JSON, a readable CSV, and a valid SVG waveform plot for 0°, 30°, and 90° cases.
- In a disposable source copy, replacing delayed propagation with instantaneous propagation makes the arrival-time test fail.

Checks cover this lossless uncoupled model only; they do not validate EMTP accuracy against a real line.
