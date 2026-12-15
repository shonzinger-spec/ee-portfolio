# Acceptance checks

- Published IEEE inverse curve reference points and CT primary-to-secondary scaling are tested.
- Settings exceed load pickup thresholds and remain sensitive to each specified fault.
- Optimized backup-minus-primary trip margin meets the required interval for all faults.
- Deliberately poor baseline settings trigger at least one miscoordination flag.
- No load-safe settings yields an explicit failure; below-pickup fault is non-tripping.
- Isolated zero-margin mutant is rejected by the coordination assertion.
- Run writes reproducible matrix, plot, and logs; Opus review status remains pending.
