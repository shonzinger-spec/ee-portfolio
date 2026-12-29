# Firmware boot image verifier

## In plain words

**What must a bootloader check before it accepts a firmware image?**

1. The verifier copies the image header once, checks its format and size, and verifies the signature against the trusted public key.
2. It then checks the signed version and memory locations, and compares the payload's hash with the signed one. Each check answers a different question about the image.
3. A correctly signed older image can still fail the version check. The test separates authorization, integrity and rollback protection.

**What the tests check**

The tests change every byte of a signed image, cut it at every length, and sign images that break one rule each. They also change the header in memory while the verifier is running. The signature check protects authenticity, while version and address checks enforce separate policy decisions. A deployed system would also need protected keys and rollback state.

[View the test log](docs/verification.log)

## Implementation

Host-reference C verifier for a versioned firmware image format. It checks image bounds, anti-rollback version, memory region and entry-point bounds, payload SHA-256 digest, and RSA-2048+ RSA-PSS/SHA-256 signature before returning authorization. OpenSSL EVP performs the cryptographic operations.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

Image layout: 56-byte big-endian header (`FWUP`, format version, reserved flags, firmware version, load address, entry point, payload size, SHA-256 digest), payload bytes, then a key-sized RSA-PSS signature over the exact header bytes. The anti-rollback floor must come from protected monotonic storage. See [security limitations](docs/model.md). Signature verification is not encryption/decryption; this demo verifies authenticity and integrity only. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
