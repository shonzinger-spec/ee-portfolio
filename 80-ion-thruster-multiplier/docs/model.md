# Model and assumptions

The circuit is a half-wave Cockcroft-Walton multiplier with `N` stages. An "AC" column of `N` capacitors rides on the transformer secondary; a "DC" column of `N` capacitors stands on ground, and its top is the output. Two diodes per stage pass charge between the columns. Each diode conducts when its forward voltage exceeds 0.65 V, with 1 Ω in series. The current through any capacitor is the sum of all currents entering or leaving its column above it, so charge is conserved exactly.

The secondary is a sine wave with amplitude proportional to the instantaneous bus voltage. Its power, divided by an assumed 82% efficiency, is drawn from a 2 mF bus capacitor fed from 28 V through 0.15 Ω.

The equations are integrated with explicit steps, 200 per switching period. The fastest charging path speeds up with the square of the stage count, so unsuitable combinations of capacitance, resistance and step are refused.

The published results for ideal diodes and a stiff source are:

- load drop `I/(f C) · (2N³/3 + N²/2 - N/6)`
- ripple `I/(f C) · N(N+1)/2`

They are used only for comparison; the simulation does not contain them.

Default values (28 V bus, transformer gain 2.0 × 0.98, 25 kHz, ten stages, 20 µF per capacitor, 50 mA load) are illustrative. Reverse recovery, capacitor ESR and leakage, winding inductance, resonance, plasma behavior, and regulation are not modeled.
