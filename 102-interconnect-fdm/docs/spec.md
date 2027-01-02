# Prompt 102 implementation specification

## Goal

Implement a Python 2D FDM electrostatic cross-section solver for configurable dielectric layers and parallel submicron conductors. Emit capacitance and quasi-static inductance matrices, a coupled SPICE subcircuit, and inspection artifacts suitable for engineering review.

## Acceptance criteria

- Validate dimensions, dielectric coverage, grid alignment, conductor overlap, and SPICE-safe unique names.
- Solve each unit conductor excitation using a finite-volume/FDM discretization with dielectric face weighting.
- Extract and write symmetric per-unit-length capacitance and vacuum-capacitance matrices.
- Derive the quasi-TEM inductance matrix and write it per unit length.
- Emit an explicit multi-section SPICE approximation with resistance and a summary of assumptions and limitations.
- Demonstrate matrix physical properties, dielectric scaling, grid sensitivity, configuration errors, and CLI output with automated tests.
- Keep synthetic example values explicitly distinguished from measured or signoff results.
