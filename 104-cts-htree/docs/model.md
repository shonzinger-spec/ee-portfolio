# Model, assumptions, and limits

## Topology

The implementation uses a deterministic, H-tree-inspired rectilinear tree. It repeatedly splits each sink cluster at the median along its larger coordinate span, creates a hub at the cluster centroid, and connects hubs using Manhattan wire length. This balances grouping depth and wire direction but is not a detailed router, legalizer, or canonical four-way H-tree placer. It does not model blockages, routing layers, congestion, slew constraints, sink clustering constraints, clock-gating cells, or real standard-cell placement.

## RC and delay

Each segment has `R = length × wire_resistance_per_um` and `C = length × wire_capacitance_per_um`. The Elmore estimate includes sink and downstream branch capacitance, and models a uniform segment with a pi approximation: its own wire capacitance contributes half of `R×C`, while far-end/downstream capacitance sees the full segment resistance. The root and unbuffered hubs use a configured driver resistance. Buffer stages add intrinsic delay and use configured output resistance and input capacitance. Units are converted so `ohm × fF × 1e-3 = ps`.

The RC-tree Elmore formulation and pi model are described in Berkeley's post-route optimization notes: [UC Berkeley ERL-97-60, Chapter 2](https://digicoll.lib.berkeley.edu/record/134309/files/ERL-97-60.pdf#page=29). This is a first-moment delay estimate; it does not solve transistor waveforms or capture slew-dependent delay.

## Optimization

The optimizer enumerates one choice (none or any configured buffer type) for each selected internal level, bounded to six levels. All hubs at one level share the same selected buffer type. It sorts candidates by whether skew meets the requested limit, then skew, worst sink delay, and modeled buffer area. This makes the search reproducible, but it does not claim a global optimum over arbitrary per-node buffer placements, sizes, or geometric relocation.

The requested sub-picosecond target is a constraint to evaluate, not a guaranteed outcome. If none of the evaluated candidates meets it, the result sets `target_met` false and reports the best bounded candidate.

## Limitations

- All geometry, wire parameters, buffer parameters, and sink loads are user-supplied or synthetic; the example is not process-calibrated.
- Manhattan segment lengths are estimated; there is no routed geometry or layer-specific parasitic extraction.
- The model omits coupling capacitance, inductance, shielding, slew propagation, PVT variation, jitter, duty-cycle distortion, clock-tree power, setup/hold impact, and extraction uncertainty.
- Buffer choices are level-uniform and bounded; arbitrary per-node sizing and true physical placement are outside scope.
- Elmore delay is a screening metric, not signoff timing. The output must be compared with a trusted CTS/STA flow before engineering use.
