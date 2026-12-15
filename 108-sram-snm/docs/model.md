# Model and limitations

## Device and transient model

Each inverter uses a piecewise square-law long-channel NMOS/PMOS current equation with explicit threshold and beta. Each storage node's KCL includes its cross-coupled inverter current and, in read/write, an access-NMOS current to an ideal bitline. The two node ODEs are `Cnode dV/dt = Ip - In + Iaccess`, integrated with SciPy `solve_ivp`. Hold disables wordline access; read raises wordline and precharges both bitlines to VDD; write raises wordline and applies complementary ideal bitline levels.

## SNM

The tool computes operation-biased inverter VTCs and mirrors the second curve to form the butterfly. It extracts SNM with Seevinck's rotated-axis method. The plane is rotated 45 degrees so the diagonal of each inscribed square becomes a vertical gap between the two curves. Each lobe's largest square side is the maximum gap divided by sqrt(2), and the cell SNM is the smaller of the two lobes. A monostable butterfly, as in write mode, therefore reports 0. An earlier version capped squares at 0.354 VDD, which made read SNM equal hold SNM; that was fixed 2026-12-14 and is covered by tests. The extraction is resolution-dependent; it is not a SPICE/TCAD-certified static-noise-margin flow. The VDD sweep is an illustrative trend from the supplied model parameters.

The butterfly method defines SNM as the side of the largest square inside the butterfly lobes; see [TU Wien SRAM stability notes](https://www.iue.tuwien.ac.at/fileadmin/phd/entner.pdf#page=116) and [Berkeley's SRAM leakage/stability report](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2008/Archive/EECS-2008-182.pdf#page=62).

## Limitations

- The square-law model omits short-channel effects, velocity saturation, channel-length modulation, body effect, mismatch, and foundry compact models.
- Read/write bitlines are ideal fixed voltages; bitline capacitance, precharge dynamics, sense amplifiers, wordline resistance, and peripheral circuitry are absent.
- Operation-biased VTC and square extraction are approximate; write SNM is not a substitute for write-trip voltage/current analysis.
- One lumped capacitance per storage node is used. The transient is illustrative, not timing or metastability signoff.
- All parameters and voltage-scaling results are synthetic; no silicon or calibrated SPICE benchmark is provided.
