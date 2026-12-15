# Prompt 112 acceptance checklist

- [x] Pure C logical-to-physical mapping for fixed raw-flash geometry.
- [x] Least-erased dynamic allocation and static wear-level relocation.
- [x] Sequenced CRC metadata journal with commit-last behavior and recovery.
- [x] Fault injection after erase, data programming, and uncommitted journal body.
- [x] Strict C11 warnings and AddressSanitizer/UndefinedBehaviorSanitizer runs.
- [ ] Independent Opus review of crash consistency, metadata CRC/commit ordering, and wear allocation.
- [ ] Port to a target flash driver and validate against actual device atomicity and power-cut behavior.
