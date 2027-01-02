# Model and limitations

## Device and transient model

Each inverter uses a piecewise square-law long-channel NMOS/PMOS current equation with explicit threshold and beta. Each storage node's KCL includes its cross-coupled inverter current and, in read/write, an access-NMOS current to an ideal bitline. The two node ODEs are `Cnode dV/dt = Ip - In + Iaccess`, integrated with SciPy `solve_ivp`. Hold disables wordline access; read raises wordline and precharges both bitlines to VDD; write raises wordline and applies complementary ideal bitline levels.

## SNM

The tool computes operation-biased inverter VTCs and mirrors the second curve to form the butterfly. It extracts SNM with Seevinck's rotated-axis method. The plane is rotated 45 degrees so the diagonal of each inscribed square becomes a vertical gap between the two curves. Each lobe's largest square side is the maximum gap divided by sqrt(2), and the cell SNM is the smaller of the two lobes. A monostable butterfly, as in write mode, therefore reports 0. Disturbing both nodes of the time simulation by a growing voltage flips the cell within 0.1 mV of this value.

## Write margin

The low bit line is held at a fixed voltage while the other is at VDD and the word line is high. The write margin is the highest voltage at which the cell no longer has two stable states, found by halving the interval. Zero means that the cell cannot be written.

## Mismatch

Each of the six transistors gets its own threshold shift from a normal distribution, 25 mV by default. The margins are then found for each cell. The average divided by the spread tells how many sigmas lie between an average cell and failure.

The butterfly method defines SNM as the side of the largest square inside the butterfly lobes; see [TU Wien SRAM stability notes](https://www.iue.tuwien.ac.at/fileadmin/phd/entner.pdf#page=116) and [Berkeley's SRAM leakage/stability report](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2008/Archive/EECS-2008-182.pdf#page=62).

## Limitations

- The square-law model omits short-channel effects, velocity saturation, channel-length modulation, body effect, leakage below threshold, and foundry compact models. The supply must therefore exceed both thresholds together.
- Read/write bitlines are ideal fixed voltages; bitline capacitance, precharge dynamics, sense amplifiers, wordline resistance, and peripheral circuitry are absent.
- Mismatch covers thresholds only. The tail is extrapolated from 300 cells, not sampled.
- One lumped capacitance per storage node is used. The transient is illustrative, not timing or metastability signoff.
- All parameters and voltage-scaling results are synthetic; no silicon or calibrated SPICE benchmark is provided.
