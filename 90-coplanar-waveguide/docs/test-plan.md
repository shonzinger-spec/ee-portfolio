# Test plan

- Check AGM `K(k)` values at zero, a known interior modulus, and the singular endpoint; check the complementary-modulus ratio.
- Compare the zero-thickness, very-wide-ground geometry against the published 0.67/0.20/0.50 mm, εr=4.2 example (approximately 52.8 Ω).
- Check expected width/gap impedance trends, finite-ground and sidewall behavior, inverse-sizing residuals, and input validation.
- Compare the field solver with an exact case, and the formula with the field solver for thirteen shapes.
- Check the manufacturing range against its worst corners, and the message for targets that cannot be reached.
- Break twenty rules one at a time; a test must fail for each.
- Run the CLI and inspect JSON, CSV dimensions, and generated plot file signatures.

These are calculations that check each other, not measurements.
