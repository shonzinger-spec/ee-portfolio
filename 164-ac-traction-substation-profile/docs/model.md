# Quasi-static traction power model

The upstream utility is a balanced 110 kV line-to-line, 50 Hz source with a per-phase Thevenin impedance. Each traction substation is a single-phase transformer attached across a configured utility phase pair. A train is served by the geographically nearest substation. Its 25 kV secondary path is modeled as transformer leakage impedance plus a distance-scaled catenary-and-return loop impedance.

Each train requests constant real power by schedule and a fixed power factor. The pantograph voltage solves `V = Vs − Zpath I` with `I = conj(S/V)` by damped fixed-point iteration. Real and reactive line losses are added at the substation. Phase-pair complex powers are transformed to phase currents using `I = conj(S/(Va−Vb))`; the utility bus voltage is `Vbus = Vsource − Zgrid Iphase`. Three-phase symmetrical components produce the negative-sequence voltage-unbalance factor `100 |V2| / |V1|`.

## Limits

This omits detailed transformer vector groups, autotransformer-fed 2×25 kV circuits, rail impedance networks, distributed propagation, frequency-dependent parameters, harmonics, faults, utility voltage controls, protection, and train electromechanics. Nearest-substation selection is a simplified radial feeding rule. The model treats traction and regeneration as constant-PF loads and is not a standards compliance or grid-connection study.
