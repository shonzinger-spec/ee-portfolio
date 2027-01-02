# Acceptance checklist

- [x] Pure C logical-to-physical mapping for fixed raw-flash geometry.
- [x] Chip model in which programming only clears bits and power can fail in any operation.
- [x] Least-erased allocation and automatic moves of resting data.
- [x] Log with checksums, completed last, and renewed in a second area when full.
- [x] Power cut at every chip operation: old or new page, nothing else changed.
- [x] Damaged data is reported, never returned.
- [x] Strict C11 warnings, AddressSanitizer and UndefinedBehaviorSanitizer runs.
- [x] Twenty-four planted faults are caught by the tests.
- [ ] Port to a target flash driver, and power-cut tests on the real device.
