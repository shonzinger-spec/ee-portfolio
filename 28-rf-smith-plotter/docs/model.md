# Model and scope

## Microstrip

For zero-thickness metal, let `u = W/h`. The tool uses Wheeler's narrow-strip expression for `u <= 3.3`, `Z0 = 60/sqrt(er) * ln(8/u + u/4)`, and the wide-strip expression above that boundary, `Z0 = 120*pi / (sqrt(er) * (u + 1.393 + 0.667*ln(u + 1.444)))`. Effective permittivity is estimated using the common quasi-static fringe-field correction `(er+1)/2 + (er-1)/2/sqrt(1 + 12/u)`, with the `u < 1` correction. These equations are approximations and omit conductor thickness and dispersion.

## Lumped matching

At the entered frequency, the search applies ideal series reactance and shunt susceptance elements in both orders. It solves the real-part condition algebraically and keeps only candidates whose calculated final impedance equals the requested real target within numerical tolerance. Positive series reactance maps to an inductor; negative series reactance maps to a capacitor. Positive shunt susceptance maps to a capacitor; negative shunt susceptance maps to an inductor. Component parasitics are not applied. The supplied complex source impedance is reported with the load's conjugate-match reflection coefficient; the synthesis target remains the requested real resistance (50 ohms by default).

Smith-chart coordinates use `Gamma = (Z - Rtarget)/(Z + Rtarget)`. Each plotted point is the ideal impedance after the load and each lumped element stage, normalized to the target resistance. This is an impedance trajectory; it does not predict measured board behavior.

## Limits

The microstrip equations are quasi-static and assume a homogeneous, isotropic substrate, a continuous ground plane, and negligible metal thickness. The matching network assumes lossless lumped parts and ideal interconnect. No board, connector, package, pad, via, component-Q, self-resonance, temperature, or fabrication model is included. A mathematically exact 50-ohm endpoint in this model is not a claim of a perfect manufactured match. Verify with a full-wave solver and VNA.

## Opus review required

Check the Wheeler regime boundary and equations, effective-permittivity treatment, component-sign mapping, both L-network derivations, source-reflection expression, normalized Smith mapping, and the exact-match validation. Review the output graph and verify it communicates the idealized model boundary.
