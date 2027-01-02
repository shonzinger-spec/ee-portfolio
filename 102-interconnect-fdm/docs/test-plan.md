# Verification checklist

- [x] Maxwell capacitance and derived inductance matrices are symmetric, positive definite, and have expected off-diagonal signs for the two-wire example.
- [x] Uniform dielectric scaling changes C proportionally while leaving quasi-TEM L unchanged.
- [x] Coarse/fine grid matrix difference stays within the declared test tolerance.
- [x] Invalid dielectric gaps, overlapping conductors, and off-grid geometry are rejected.
- [x] CLI produces parseable matrices, summary, SPICE subcircuit, and PNG plot.
- [x] Layered plates and a square wire in a square shield match exact values within 0.3%.
- [x] L times C gives the speed of light in the material.
- [x] The netlist adds up to the whole line, and its delay in ngspice matches theory.
- [x] Each of twenty-one single-rule faults makes a test fail.
- [ ] Compare against an independent field solver or published benchmark with matching geometry before claiming engineering accuracy.
