# Firmware boot image verifier

## In plain words

Before a bootloader transfers control to a firmware image, it has to establish that the image is authentic, current enough and mapped to an allowed region. This C example makes that decision on a host computer without starting the supplied program.

**What the tests check**

The tests change the payload, version and image boundaries to check which inputs the verifier rejects. The signature check protects authenticity, while version and address checks enforce separate policy decisions. A deployed system would also need protected keys and rollback state.

[View the test log](docs/verification.log)

## Implementation

Host-reference C verifier for a versioned firmware image format. It checks image bounds, anti-rollback version, memory region and entry-point bounds, payload SHA-256 digest, and RSA-2048+ RSA-PSS/SHA-256 signature before returning authorization. OpenSSL EVP performs the cryptographic operations.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

Image layout: 56-byte big-endian header (`FWUP`, format version, reserved flags, firmware version, load address, entry point, payload size, SHA-256 digest), payload bytes, then a key-sized RSA-PSS signature over the exact header bytes. The anti-rollback floor must come from protected monotonic storage. See [security limitations](docs/model.md). Signature verification is not encryption/decryption; this demo verifies authenticity and integrity only. **Opus review is required before considering this verified.**
