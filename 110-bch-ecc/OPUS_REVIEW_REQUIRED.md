# Opus review required — Prompt 110

The BCH(15,7), t=2 RTL and testbench are implemented; independent review is pending. Please verify the GF(16) primitive polynomial and multiply/inverse logic, generator polynomial, syndrome conventions, specialized Berlekamp–Massey equations, Chien-search exponent/index mapping, correction count, and failure handling for >2 errors. The testbench's encoder should be checked independently. No synthesis/timing or flash-controller readiness claim is made. Record review findings in `docs/verification.log` before marking verified.
