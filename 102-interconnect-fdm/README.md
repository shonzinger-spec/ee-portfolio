# Interconnect FDM extractor

## In plain words

**How strongly can a voltage change on one chip wire affect a neighboring wire?**

1. The solver draws conductors and insulating layers on a grid and sets one conductor to a known voltage.
2. It solves for voltage in the surrounding space, then uses the electric field at each conductor to estimate charge.
3. The driven wire’s charge gives its own capacitance term. Charge on its neighbor reveals coupling, which changes when the insulating material changes.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#102)** · [View the source code](interconnect/solver.py)

Conductor brightness follows the two capacitance terms across the dielectric sweep.

[![Interconnect field extraction · C11 and −C12 · Relative permittivity](../docs/motion/102.gif)](https://shonzinger-spec.github.io/ee-portfolio/#102)

**Reading the results**

The preview sweeps dielectric permittivity in a uniform two-conductor test geometry. C11 describes the driven conductor’s diagonal term and −C12 shows the magnitude of the coupling term. The separate layered example below uses the geometry specified in its input file.

## Implementation

A small, reproducible 2D electrostatic finite-difference solver for layered dielectric cross-sections with rectangular signal conductors. It extracts a Maxwell capacitance matrix, derives a quasi-TEM inductance matrix from a second vacuum solve, and writes CSV matrices, a plot, JSON summary, and a one-section coupled SPICE approximation.

## Simulation output

![Matrices](output/matrices.png)

## Run

```bash
python -m pip install -r requirements.txt
python -m interconnect --input examples/stack.json --output output
pytest -q
```

Input lengths are in micrometres and line length is in millimetres. The example is synthetic. Every conductor and dielectric interface must align to `grid_um`. The cross-section's four outer edges are ideal ground; expand the domain and refine the grid to assess sensitivity.

## Outputs

- `capacitance_f_per_m.csv`: Maxwell matrix, diagonal positive and mutual terms non-positive.
- `vacuum_capacitance_f_per_m.csv`: same geometry with all relative permittivities set to one.
- `inductance_h_per_m.csv`: quasi-TEM estimate from the vacuum capacitance matrix.
- `interconnect.subckt.spice`: one lumped coupled section over the configured line length.
- `summary.json`, `matrices.png`: extracted values, assumptions, and visualization.

This is a teaching and screening tool, not signoff extraction. Review [the model notes](docs/model.md) and [verification record](docs/verification.log) before interpreting results. **Opus review is required before this project is considered verified.**
