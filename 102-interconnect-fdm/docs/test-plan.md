# Verification checklist

- [x] Maxwell capacitance and derived inductance matrices are symmetric, positive definite, and have expected off-diagonal signs for the two-wire example.
- [x] Uniform dielectric scaling changes C proportionally while leaving quasi-TEM L unchanged.
- [x] Coarse/fine grid matrix difference stays within the declared test tolerance.
- [x] Invalid dielectric gaps, overlapping conductors, and off-grid geometry are rejected.
- [x] CLI produces parseable matrices, summary, SPICE subcircuit, and PNG plot.
- [x] A deliberately broken dielectric-permittivity implementation is caught by the negative gate.
- [ ] Opus independent engineering review of equations, discretization, boundaries, and SPICE semantics.
- [ ] Compare against an independent field solver or published benchmark with matching geometry before claiming engineering accuracy.
