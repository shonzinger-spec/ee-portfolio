# Acceptance checks

- The 64-element, 28 GHz, half-wavelength array steers its normalized principal-plane peak to 45 degrees within 0.01 degrees, and its width matches the textbook value.
- Phase commands follow the documented sign convention; quantization error stays within half a phase step.
- Broadside steering produces zero relative phase and delay; positive and negative scans mirror correctly.
- Input validation rejects invalid arrays, nonfinite values, and invalid steering angles.
- CLI generates the 64-row phase table, principal-plane CSV, JSON summary, and 2D and 3D SVG plots.
- Pattern, peak, width and strongest other lobe match a separate calculation for six arrays.
- Wide spacing, coarse phase settings and beams at the end of the array produce warnings.
- The 3D drawing includes the top of the beam at every steering angle tested.
- Each of twenty single-rule faults must make a test fail.
- Documentation distinguishes ideal array factor from real element radiation and claims no hardware, regulatory, or 5G qualification.
