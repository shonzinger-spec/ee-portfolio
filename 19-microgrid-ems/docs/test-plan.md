# Acceptance checks

- Each hourly power balance holds, diesel output follows its binary operating limits, and battery charge/discharge do not overlap.
- Battery state follows efficiency-adjusted energy dynamics, remains within bounds, and ends at its initial energy.
- The example uses battery price arbitrage and diesel during an expensive peak when cost-effective, with no unserved load.
- An intentionally supply-deficient case reports unserved energy rather than silently becoming infeasible.
- Invalid arrays are rejected; solver failures are reported as errors.
- The isolated disabled-battery mutant is detected by the price-spread test.
- Documented tests and run generate reproducible logs, CSV, and plot.
- Opus review status is prominent and remains pending.
