# Acceptance checks

- Line wave speed and characteristic impedance derive from per-kilometer L/C converted to SI units.
- Two-ended location estimates at near, middle, and far points remain within the modeled 100 m tolerance under seeded noise.
- A known endpoint clock skew biases the result and a supplied correction improves it.
- Matched-filter arrival timing resolves a clean synthetic pulse to sub-sample precision.
- Out-of-line fault locations are rejected; reversed TDOA sign is detected by the negative gate.
- Documented run creates CSV/plot/log artifacts; Opus review status remains pending.
