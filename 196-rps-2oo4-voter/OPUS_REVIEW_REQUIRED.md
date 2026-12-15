# Opus review required

**Status: awaiting independent review.** Codex implementation and host checks are complete; this is not an Opus approval or safety qualification.

Please review the source and rerun `make test` and `make negative-gate`. In particular, verify:

1. The 2oo4 semantics, including whether each measurement group should trip independently.
2. Peer-spread filtering behavior for 3–1, 2–2, and fewer-than-two-valid channel cases.
3. Timestamp age, rollover, invalid-mask, and reset/latch semantics.
4. Integer widths, overflow behavior, compiler portability, and API assumptions.
5. That the documented host polling check is not mistaken for a real 15 ms WCET or hardware response guarantee.
6. That no claim of IEC/IEEE 60880:2026 or MISRA C:2025 compliance is made.

Any changes proposed during review should be recorded separately with their rationale and test evidence. Do not deploy this educational example to control equipment.
