# Verification plan

- Verify the 13-case uncertainty set includes nominal, both frequency/gain extremes, and low/high damping corners.
- Run the seeded optimizer and require its declared finite-case stability, phase-margin, gain-margin, sensitivity, and crossover constraints to pass.
- Check closed-loop poles and a nominal step response are finite and stable.
- Mutate the uncertainty enumerator to return only the nominal plant and require the corner-coverage test to fail.
- Parse the CLI JSON, robust-case CSV, frequency-response CSV, step-response CSV, and SVG output.

These checks cover deterministic calculations on an assumed two-mode plant. They do not establish a formal H-infinity bound, robust stability for a continuous uncertainty set, performance on aerospace/HDD hardware, or hardware safety.
