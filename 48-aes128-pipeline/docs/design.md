# AES-128 pipeline design and limits

The 128-bit state is represented as 16 bytes in column-major AES order. Stage zero performs the initial AddRoundKey. Ten registered round stages perform SubBytes, ShiftRows, MixColumns (omitted in round 10), AddRoundKey, and the round-key expansion. S-box lookups are combinational case tables. MixColumns uses `xtime` with shifts and XORs. The key schedule uses RotWord, SubWord, Rcon, and XOR chains.

The pipeline accepts one independent plaintext/key block every clock and produces one ciphertext per clock after the pipeline fills. It has no ready/backpressure or key caching; each input may carry a different key, which expands through the pipeline alongside its state. Reset invalidates every stage.

The testbench checks four AES-128 known-answer vectors from NIST SP 800-38A Appendix F.1.1 (ECB-AES128) and the worked AES-128 example in FIPS 197. It switches keys mid-stream to check that round keys remain aligned with their data blocks. A second testbench sends 2,000 random key and block pairs, with gaps, and checks each result and its latency of 11 clock edges. Its reference is a separate AES-128 in Python that calculates the S-box from its definition.

These are conformance checks for the block transform, not security validation of this implementation.

This RTL is not side-channel hardened, masked, fault resistant, formally verified, or timing verified. Yosys synthesizes it without problems. It is not a complete cryptographic module: no mode, IV/nonce handling, authentication, key protection, secure zeroization, or integration controls are present. Do not use it to protect data without expert review and a vetted cryptographic implementation.
