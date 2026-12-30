# Acceptance checks

- Single-diode substring equation gives a finite monotonic I-V response and a positive P-V maximum.
- Partial shading lowers available maximum power in a controlled profile comparison.
- Incremental-conductance direction follows dP/dV = I + V*dI/dV; P&O reverses its perturbation when measured power falls.
- Both controller/converter runs remain finite and duty stays within configured limits.
- Tracked power is compared with the highest peak for every cloud pattern, and converter energy is accounted for.
- Each negative-gate mutant makes a test fail.
- Documented run creates a repeatable CSV/plot comparison and logs outputs.
- The review record lists what was checked and what remains.
