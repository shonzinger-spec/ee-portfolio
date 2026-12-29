# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The PSS parameters, length arithmetic and address bounds are correct. 200,000 random inputs were rejected with no sanitizer findings. Problems corrected:

- **The header was read twice.** If memory changed between parsing and signature checking, a forged header and payload could be accepted with a genuine signature. The verifier now copies the header once, and a test swaps it during verification.
- The version, addresses and payload digest were used before the signature was checked. The signature now comes first.
- Seven of eight weakened verifiers passed the tests. The gate now catches fourteen.
- The source was too dense to review, and has been laid out one step at a time.

## Remaining limits

The payload is hashed in place. If it can change after that, the caller must verify and boot a copy in protected memory. There is no product identifier, key rotation or protected rollback counter. This is a host reference, not a deployable bootloader.
