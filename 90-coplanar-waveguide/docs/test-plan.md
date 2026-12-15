# Test plan

- Check AGM `K(k)` values at zero, a known interior modulus, and the singular endpoint; check the complementary-modulus ratio.
- Compare the zero-thickness, very-wide-ground geometry against the published 0.67/0.20/0.50 mm, εr=4.2 example (approximately 52.8 Ω).
- Check expected width/gap impedance trends, finite-ground and sidewall behavior, inverse-sizing residuals, and input validation.
- Run an isolated negative mutation that scales the impedance equation; the reference tests must fail.
- Run the CLI and inspect JSON, CSV dimensions, and generated plot file signatures.

The reference value is a calculator cross-check, not independent measurement or full-wave validation.
