# Acceptance checks

- Default run produces a near-1 kV output and a finite sampled ripple under the illustrative load.
- Higher output current lowers the settled output and input-bus voltage; zero load approaches the ideal stage sum.
- Invalid configurations fail clearly; stage-count changes affect the ideal multiplier voltage.
- CLI writes machine-readable summary and trace plus a viewable SVG.
- A deliberately increased diode-drop loss must be detected by the negative gate.
- README and review handoff identify reduced-order assumptions and forbid hardware/flight claims.
