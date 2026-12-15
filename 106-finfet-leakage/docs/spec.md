# Prompt 106 implementation specification

Implement a Python leakage profiler for an illustrative sub-10-nm HKMG FinFET. Separate thermionic subthreshold current, source-to-drain tunneling, and gate direct tunneling; sweep channel length and temperature; produce tabular and plotted static-power profiles.

## Acceptance checks

- [x] Reject nonpositive/invalid inputs and channel lengths of 10 nm or larger.
- [x] Calculate nonnegative component currents and sum them into total leakage and static power.
- [x] Show temperature sensitivity in the thermionic component and length sensitivity in source-drain WKB transmission.
- [x] Show gate tunneling sensitivity to oxide thickness and dielectric parameter.
- [x] Generate a length/temperature CSV, JSON summary, and PNG profile plot.
- [x] Catch an isolated WKB-action mutant with a negative gate.
- [ ] Independent Opus review of WKB integral, electrostatic approximations, units, and parameter magnitudes.
- [ ] Compare trends and absolute currents against calibrated TCAD or measured devices before claiming predictive accuracy.
