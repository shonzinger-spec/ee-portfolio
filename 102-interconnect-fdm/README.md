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

Resistance matters most in wires this small. In a simulation of the exported 1 mm circuit, driven through 50 Ω, the edge reaches the far end after 15.6 ps and does not overshoot. With resistance left out it arrives after 11.2 ps and overshoots by 9%.

## Implementation

A small, reproducible 2D electrostatic finite-difference solver for layered dielectric cross-sections with rectangular signal conductors. It extracts a Maxwell capacitance matrix, derives a quasi-TEM inductance matrix from a second vacuum solve, adds each wire's DC resistance, and writes CSV matrices, a plot, JSON summary, and a coupled SPICE circuit.

## Simulation output

![Matrices](output/matrices.png)

## Run

```bash
python -m pip install -r requirements.txt
python -m interconnect --input examples/stack.json --output output
pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

Input lengths are in micrometres and line length is in millimetres. The example is synthetic. Every conductor and dielectric interface must align to `grid_um`. The cross-section's four outer edges are ideal ground. `sensitivity.csv` shows what happens with a finer grid and with the sides and top further away; the program warns if that changes anything by more than 5%. `resistivity_ohm_m` sets the metal, bulk copper by default.

## Outputs

- `capacitance_f_per_m.csv`: Maxwell matrix, diagonal positive and mutual terms non-positive.
- `vacuum_capacitance_f_per_m.csv`: same geometry with all relative permittivities set to one.
- `inductance_h_per_m.csv`: quasi-TEM estimate from the vacuum capacitance matrix.
- `resistance_ohm_per_m.csv`: DC resistance of each wire.
- `sensitivity.csv`: effect of grid size and of the grounded box.
- `interconnect.subckt.spice`: ten coupled sections over the configured line length, with pins at both ends.
- `summary.json`, `matrices.png`: extracted values, assumptions, and visualization.

This is a teaching and screening tool, not signoff extraction. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
