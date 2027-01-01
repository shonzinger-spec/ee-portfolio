# Acceptance checks

- Radix-2 FFT matches impulse and single-bin tone references and rejects invalid lengths.
- Seeded complex IF noise is repeatable for a fixed seed and changes for a different seed.
- Range and Doppler axes match the configured sweep and carrier formulas.
- Default multiple-target simulation recovers both target ranges within 1 cm and signed closing velocities within 1 cm/s of the simulated values.
- The map matches a separate numpy calculation. Noise alone gives no detections, and the false-alarm rate is the one asked for.
- Weak targets beside strong ones are found, and one strong target gives one detection.
- Zero signal yields no false peaks; invalid out-of-range targets are rejected.
- CLI writes the full range-Doppler CSV, detections CSV, IF preview, JSON summary, and SVG map.
- Each of twenty single-rule faults must make a test fail.
