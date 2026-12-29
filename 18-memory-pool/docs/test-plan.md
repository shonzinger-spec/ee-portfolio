# Acceptance checks

- API rejects uninitialized allocation and initializes all free-list metadata.
- Every returned payload is max-aligned, unique while allocated, and the pool fails cleanly on exhaustion.
- Free/reallocate reuses the released block; invalid, interior, external, and duplicate pointers are rejected.
- Statistics match capacity, usage, high-water mark, and error counts.
- Full lifecycle preserves allocator invariants; each negative-gate mutant is detected by a named check.
- Build uses strict C11 warnings as errors and captured logs include tool version and command status.
- One-byte overruns on either side of a block are reported as corruption.
- Blocks are zero when allocated and after being freed.
- Threads never hold the same block at once.
