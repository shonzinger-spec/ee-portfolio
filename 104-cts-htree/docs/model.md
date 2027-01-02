# Model, assumptions, and limits

## Topology

The implementation uses a deterministic, H-tree-inspired rectilinear tree. It repeatedly splits each sink cluster at the median along its larger coordinate span, and connects the groups using Manhattan wire length. The simple tree puts each hub at the average position of its sinks. The balanced tree works from the sinks up. Between two branches a distance `L` apart, with delays `ta`, `tb` and loads `Ca`, `Cb`, it joins them at `x = ((tb − ta)/r + L(Cb + cL/2)) / (Ca + Cb + cL)` from the first, where both delays are equal. If `x` falls outside the wire, the hub sits at the slower branch and the other wire is lengthened until its delay matches. This balances grouping depth and wire direction but is not a detailed router, legalizer, or canonical four-way H-tree placer. It does not model blockages, routing layers, congestion, slew constraints, sink clustering constraints, clock-gating cells, or real standard-cell placement.

## RC and delay

Each segment has `R = length × wire_resistance_per_um` and `C = length × wire_capacitance_per_um`. The Elmore estimate includes sink and downstream branch capacitance, and models a uniform segment with a pi approximation: its own wire capacitance contributes half of `R×C`, while far-end/downstream capacitance sees the full segment resistance. Only the clock source uses the configured driver resistance. A hub without a buffer is just a joint, and its load is seen by the driver before it. Buffer stages add intrinsic delay and use configured output resistance and input capacitance. Units are converted so `ohm × fF × 1e-3 = ps`.

The RC-tree Elmore formulation and pi model are described in Berkeley's post-route optimization notes: [UC Berkeley ERL-97-60, Chapter 2](https://digicoll.lib.berkeley.edu/record/134309/files/ERL-97-60.pdf#page=29). This is a first-moment delay estimate; it does not solve transistor waveforms or capture slew-dependent delay.

## Optimization

The optimizer enumerates one choice (none or any configured buffer type) for each selected internal level, bounded to six levels. All hubs at one level share the same selected buffer type. The balanced tree is rebuilt for each choice. Among candidates that meet the skew limit the fastest wins, then the smallest buffer area. If none does, the least skew wins. This makes the search reproducible, but it does not claim a global optimum over arbitrary per-node buffer placements, sizes, or geometric relocation.

The requested sub-picosecond target is a constraint to evaluate, not a guaranteed outcome. If none of the evaluated candidates meets it, the result sets `target_met` false and reports the best bounded candidate.

## Variation

For 500 chips, each wire's resistance and capacitance and each buffer's delay and resistance are multiplied by independent random factors with a standard deviation of 5%. The result gives the median skew and the value that 19 of 20 chips stay below.

## Limitations

- All geometry, wire parameters, buffer parameters, and sink loads are user-supplied or synthetic; the example is not process-calibrated.
- Manhattan segment lengths are estimated; there is no routed geometry or layer-specific parasitic extraction.
- The model omits coupling capacitance, inductance, shielding, slew propagation, common variation of supply and temperature, jitter, duty-cycle distortion, clock-tree power, setup/hold impact, and extraction uncertainty.
- Buffer choices are level-uniform and bounded; arbitrary per-node sizing and true physical placement are outside scope.
- Elmore delay is a screening metric, not signoff timing. The output must be compared with a trusted CTS/STA flow before engineering use.
