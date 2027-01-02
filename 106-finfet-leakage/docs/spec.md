# Specification

A Python leakage profiler for an illustrative sub-10-nm FinFET with high-k insulation. It separates current over the barrier, source-to-drain tunneling and gate tunneling, and sweeps channel length and temperature.

## Acceptance checks

- [x] Invalid, missing and switched-on settings are refused. Channels up to 20 nm are allowed for comparison.
- [x] Components add up to total leakage and static power.
- [x] Shorter channels leak more, and heat acts mostly on the current over the barrier.
- [x] Gate tunneling follows insulation thickness and voltage.
- [x] Barrier, tunneling, filled states and current match independent formulas.
- [x] A length and temperature CSV, a JSON summary and a plot are written.
- [x] Twenty planted faults are caught by the tests.
- [ ] Comparison with calibrated TCAD or measured devices, before claiming predictive accuracy.
