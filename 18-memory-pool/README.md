# Static fixed-block memory allocator (simulated, open source)

A C11 allocator for deterministic fixed-size blocks backed by a compile-time static array. Allocation and freeing use a singly linked free list, so the allocator fast path does not scan the pool or call the C heap. It checks exact payload pointers, max-alignment, double frees, per-block guard words, state signatures, allocation exhaustion, and free-list integrity. Statistics track free/used blocks, high-water usage, allocation failures, invalid frees, and detected corruption.

## Run

```sh
make test
make negative
```

The test program covers initialization, aligned unique allocations, exhaustion, block reuse, invalid and repeated frees, metrics, and allocator invariants. The isolated negative gate compiles a mutant that repeatedly returns the first block and confirms the uniqueness test rejects it. See `docs/validation.log` and `docs/negative_gate.log` for captured runs.

This is a host-side teaching model, not a safety-certified or MISRA-compliant allocator. It uses a C11 atomic spin lock; an embedded port must replace it with a suitable bounded platform critical section and validate interrupt/task usage. Guard words detect selected overwrites when checked, not arbitrary memory corruption. Pointer provenance and invalid-pointer checks cannot make arbitrary hostile pointers safe in C. No heap fallback, variable-size allocation, coalescing, or real-time WCET certification is provided. Independent Opus review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
