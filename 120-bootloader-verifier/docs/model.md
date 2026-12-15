# Image format and security boundaries

## Verification order

The verifier parses a fixed-layout big-endian header, validates the input buffer size and payload length, requires an RSA key of at least 2048 bits, checks that the firmware version meets a caller-supplied anti-rollback floor, and verifies load/entry bounds using 64-bit intermediate address arithmetic. It computes SHA-256 over the payload and constant-time compares the result to the manifest digest. It then verifies RSA-PSS with SHA-256 and digest-length salt over the exact 56-byte header. Authorization is returned only after every check succeeds.

The caller must not copy, decrypt, or execute the image until `BV_OK`. The anti-rollback floor must be loaded from protected monotonic storage and committed only after the platform's confirmed-boot policy. This host implementation does not modify rollback state.

## Limits requiring review

- OpenSSL EVP is used for cryptography; this is not a bare-metal cryptographic implementation. Porting requires a maintained provider/library, constant-time review, and target-specific integration.
- The image is signed, not encrypted. Confidentiality/decryption is outside this implementation.
- Only RSA-PSS/SHA-256 keys of at least 2048 bits are accepted. There is no key rotation, certificate chain, revocation, or trust-store policy.
- The test creates a fresh key in memory. It is not a production trust anchor and no private test key is shipped.
- Region policy, secure storage of rollback counters, TOCTOU protection of external flash, DMA/cache isolation, watchdog behavior, fallback/recovery mode, and secure boot chain are platform responsibilities.
- Tests cover host crypto success/failure cases, not side-channel resistance, fault injection, safety certification, or hardware boot behavior.
