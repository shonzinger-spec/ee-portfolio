# Opus review required

**Status: Pending independent review. This project has not been reviewed by Opus.**

Please verify the implementation and evidence independently before accepting this project into the portfolio.

## Review checklist

- [ ] Compare all 5b/6b, 3b/4b, alternate D.x.7, and K-code mappings and bit order with the cited IBM 8b/10b tables.
- [ ] Check running-disparity transition behavior, including neutral sub-blocks, K28 special encoding, and invalid K requests.
- [ ] Check decoder classification of invalid code groups versus valid symbols with incorrect running disparity.
- [ ] Check comma acquisition at all 10 bit phases, K28.5 polarity handling, framing-phase metric, and subsequent word boundaries.
- [ ] Review packetizer handshakes and confirm that the documented K28.5/payload/K29.7 framing convention is clearly labeled as project-specific.
- [ ] Re-run `make test`; confirm the 29 reference vectors, 1081 link-core checks, and 3 packetizer checks pass.
- [ ] Confirm the documented limitations: no analog CDR, asynchronous CDC/metastability support, protocol compliance, synthesis/timing, transceiver, board, or measured-link evidence.

## Evidence available

- `make test` uses Icarus Verilog and `vvp` to compile and run the self-checking testbenches.
- `tests/test_reference_vectors.py` checks 29 published vectors independently of the RTL round-trip loop.
- `tools/gen_tables.py` generates the encoder and decoder tables from the documented reference values and checks that the per-RD decoder mapping is unambiguous.
