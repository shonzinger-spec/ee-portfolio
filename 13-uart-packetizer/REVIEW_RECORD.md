# Independent review record

Review date: 2026-12-14

A fresh-context, read-only reviewer audited the CRC-32/ISO-HDLC parameters and known vector, frame layout and endianness, canonical byte escaping, incremental parser transitions, malformed and truncated frames, oversize handling, parser memory bounds, the deterministic fault model, mutant isolation, and README-to-log traceability.

The reviewer raised findings for non-canonical escape continuations, escaped-payload bit-clear targeting, an over-broad unexpected-SOF mutant, truncation terminology, CRC polynomial terminology, the nullable callback contract, an unsourced wire-expansion number, and cache artifacts. The implementation, tests, mutation gate, logs, and README were corrected for those findings.

The final re-review independently confirmed all 256 possible escape continuations, the escaped-byte fault target, M5/M6 isolation, truncation wording, CRC terminology, callback behavior, README/log traceability, and the four final gates. It reported no P0, P1, P2, or P3 code findings.

Status: **APPROVED**.
