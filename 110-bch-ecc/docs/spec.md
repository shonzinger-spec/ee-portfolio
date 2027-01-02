# Acceptance checklist

- [x] Synthesizable fixed BCH decoder module with parallel syndrome outputs.
- [x] Berlekamp–Massey t=2 locator solution and Chien search with error-bit correction.
- [x] Residual-syndrome failure flag.
- [x] Synthesizable encoder, checked for all 128 messages.
- [x] Every possible received word compared with a nearest-codeword search.
- [x] Undetected three-bit errors counted and stated.
- [x] Sixteen planted faults are caught by the tests.
- [ ] A pipelined flash ECC design, only after separate requirements and review.
