# Acceptance checks

- API rejects uninitialized allocation and initializes all free-list metadata.
- Every returned payload is max-aligned, unique while allocated, and the pool fails cleanly on exhaustion.
- Free/reallocate reuses the released block; invalid, interior, external, and duplicate pointers are rejected.
- Statistics match capacity, usage, high-water mark, and error counts.
- Full lifecycle preserves allocator invariants; negative mutant is detected by the independent-block uniqueness assertion.
- Build uses strict C11 warnings as errors and captured logs include tool version and command status.
- Opus review requirement is prominent and remains pending.
