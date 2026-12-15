# Opus review required — Prompt 120

The verifier and host tests are complete; independent Opus security review is pending. Review canonical bytes, parser bounds, RSA key validation, PSS parameters, verify-before-use sequence, anti-rollback assumptions, external-memory TOCTOU risks, and missing encryption semantics. This OpenSSL host reference is not a certified bootloader. Do not mark it deployment-ready until target trust-anchor/rollback storage and hardware boot integration are independently reviewed.
