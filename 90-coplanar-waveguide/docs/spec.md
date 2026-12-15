# Prompt 90 specification

Build a small engineering calculator for grounded coplanar waveguide (GCPW): compute quasi-static characteristic impedance and effective permittivity from trace width, slot gap, substrate height and permittivity, copper thickness, and finite coplanar-ground width. The program also solves for trace width or gap that reaches a target impedance and reports geometry sweeps.

Inputs use millimetres and ohms. Nominal CLI defaults are W=0.67 mm, G=0.20 mm, H=0.50 mm, relative permittivity 4.2, copper thickness 35 µm, coplanar ground width 5 mm, and target 50 Ω. Inputs must be finite and physically positive (except copper thickness may be zero); relative permittivity must be at least one. Inverse sizing requires a sign-changing bracket and reports an error when the requested target is outside the bracket.

Outputs are machine-readable JSON and CSV, plus PNG plots. These are simulated calculations from closed-form quasi-static conformal mapping; they are not measured board results, a full-wave solution, or a fabrication sign-off.
