# Model and scope

## Microstrip

For zero-thickness metal, let `u = W/h`. The tool uses Hammerstad and Jensen's quasi-static formulas: the impedance of the line in air, divided by the square root of the effective permittivity. The effective value is lower than the board material's own, because part of the field is in air. Conductor thickness and dispersion are left out.

The tests compare impedance and effective permittivity with a separate numerical solution, which finds the charge on the strip using images in the board (Silvester's method). They agree within 0.6% for `u` from 0.3 to 10 and permittivity from 1 to 9.8.

## Lumped matching

At the design frequency, the tool finds every match with at most two parts, in both orders. A part that turns out to be zero is left out, which gives single-part matches. Every load with positive resistance has at least one match. Each result is checked from its part values.

Smith-chart coordinates use `Gamma = (Z - Rtarget)/(Z + Rtarget)`. The drawn path brings each part in gradually: a series part moves along a circle of constant resistance, and a shunt part along a circle of constant conductance.

The source impedance is reported with the load's conjugate-match reflection coefficient. The matching target remains the requested real resistance, 50 ohms by default.

## Away from the design frequency

The load is taken as a resistor in series with one inductor (positive reactance) or capacitor (negative reactance). `results/sweep.csv` holds the reflection for each match. `results/match.json` holds the range with reflection below 0.1, and the worst reflection at the design frequency when both parts may be 5% high or low.

## Limits

Lumped parts are lossless and ideal. No board, connector, package, pad, via, part quality factor, self-resonance, temperature, or fabrication model is included. An exact endpoint in this model is not a claim of a perfect manufactured match. Verify with a full-wave solver and a network analyzer.
