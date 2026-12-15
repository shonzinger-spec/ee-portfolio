# Acceptance checks

- Radix-2 FFT matches impulse and single-bin tone references and rejects invalid lengths.
- Seeded complex IF noise is repeatable for a fixed seed and changes for a different seed.
- Range and Doppler axes match the configured sweep and carrier formulas.
- Default multiple-target simulation recovers both target ranges and signed closing velocities within the stated grid tolerances.
- Zero signal yields no false peaks; invalid out-of-range targets are rejected.
- CLI writes the full range-Doppler CSV, detections CSV, IF preview, JSON summary, and SVG map.
- An isolated Doppler-axis sign mutation must fail the two-target detection acceptance test.
