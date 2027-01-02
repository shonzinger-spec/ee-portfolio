# Code parameters, decoder, and limits

The selected code is binary BCH(15,7) with designed distance five, correcting up to two errors. GF(16) uses primitive polynomial x⁴+x+1; alpha is the field element 2. The systematic encoder `bch15_7_encoder` divides the 15-bit message polynomial by g(x)=x⁸+x⁷+x⁶+x⁴+1. RTL bit i denotes the coefficient of x^i.

The combinational decoder computes S1…S4 from all received bits. For t=2 it solves the equivalent two-step syndrome recurrence (the t=2 specialization of Berlekamp–Massey), then evaluates the degree-two error-locator polynomial at inverse powers of alpha for all 15 positions. Located bits are toggled and the output is checked by recomputing all four syndromes. `decode_fail` flags a nonzero residual syndrome or an invalid root count.

## Limits

- This is combinational, fixed-length BCH(15,7), t=2 logic; it is not a generic BCH/RS engine, pipelined flash controller, or memory interface.
- More than two errors are not guaranteed to be detected. Three errors can land within two bits of another codeword. This happens for 180 of the 455 patterns (39.6%), and the decoder then returns that other message.
- Yosys synthesizes both modules without reported problems. No timing, power or physical implementation result is claimed.
- The testbench has its own polynomial-division encoder. It compares the decoder with a nearest-codeword search for every possible received word.
