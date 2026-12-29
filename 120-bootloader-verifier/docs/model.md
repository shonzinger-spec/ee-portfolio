# Image format and security boundaries

## Verification order

The verifier copies the 56-byte header out of the image once and uses only that copy. It parses the fixed big-endian layout, validates the input buffer size and payload length, and requires an RSA key of at least 2048 bits. It then verifies RSA-PSS with SHA-256 and digest-length salt over the copied header. Only after that does it check the version against a caller-supplied anti-rollback floor, check load/entry bounds using 64-bit intermediate address arithmetic, and compare the payload's SHA-256 with the signed digest in constant time. Authorization is returned only after every check succeeds.

The single header copy stops a changing header from being paired with a genuine signature. It cannot protect the payload: if external memory can change after hashing, the caller must first copy the whole image into protected RAM, then verify and boot that copy.

The caller must not copy, decrypt, or execute the image until `BV_OK`. The anti-rollback floor must be loaded from protected monotonic storage and committed only after the platform's confirmed-boot policy. This host implementation does not modify rollback state.

## Limits requiring review

- OpenSSL EVP is used for cryptography; this is not a bare-metal cryptographic implementation. Porting requires a maintained provider/library, constant-time review, and target-specific integration.
- The image is signed, not encrypted. Confidentiality/decryption is outside this implementation.
- Only RSA-PSS/SHA-256 keys of at least 2048 bits are accepted. There is no key rotation, certificate chain, revocation, or trust-store policy.
- The test creates a fresh key in memory. It is not a production trust anchor and no private test key is shipped.
- The header has no product or board identifier, so an image signed with the same key for another product is accepted if its addresses fit.
- Region policy, secure storage of rollback counters, TOCTOU protection of external flash, DMA/cache isolation, watchdog behavior, fallback/recovery mode, and secure boot chain are platform responsibilities.
- Tests cover host crypto success/failure cases, not side-channel resistance, fault injection, safety certification, or hardware boot behavior.
