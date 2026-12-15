# Code parameters, decoder, and limits

The selected code is binary BCH(15,7) with designed distance five, correcting up to two errors. GF(16) uses primitive polynomial x⁴+x+1; alpha is the field element 2. The systematic encoder in the testbench divides the 15-bit message polynomial by g(x)=x⁸+x⁷+x⁶+x⁴+1. RTL bit i denotes the coefficient of x^i.

The combinational decoder computes S1…S4 from all received bits. For t=2 it solves the equivalent two-step syndrome recurrence (the t=2 specialization of Berlekamp–Massey), then evaluates the degree-two error-locator polynomial at inverse powers of alpha for all 15 positions. Located bits are toggled and the output is checked by recomputing all four syndromes. `decode_fail` flags a nonzero residual syndrome or an invalid root count.

## Limits

- This is combinational, fixed-length BCH(15,7), t=2 logic; it is not a generic BCH/RS engine, pipelined flash controller, or memory interface.
- More than two errors are not guaranteed to be detected or corrected; a miscorrection can occur if the received word is within the decoder's bounded-distance output behavior.
- No timing, area, power, synthesis, formal verification, or physical implementation result is claimed.
- The testbench implements an independent polynomial-division encoder and exhaustively checks all weight-1 and weight-2 error locations for one codeword plus all no-error messages. Opus should independently verify polynomial convention, GF arithmetic, BM equations, and Chien position mapping.
