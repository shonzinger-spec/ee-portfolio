# Static fixed-block memory allocator (simulated, open source)

## In plain words

**What happens when embedded software runs out of memory blocks?**

1. At startup the allocator links a fixed set of equal-sized blocks. A request takes the first free block without searching the entire pool.
2. Returning a valid block puts it back on the list. Invalid pointers and attempts to return the same block twice trigger checks.
3. Request one more block than the pool holds, then free one and retry. This distinguishes expected exhaustion from a lost block.

**What the tests check**

The tests fill the pool, return blocks and check that the allocator can reuse them without handing out the same live address twice. A deliberately broken allocator exercises that last check. The high-water mark tells you how close the workload came to exhausting the pool.

[View the test log](docs/validation.log)

## Implementation

A C11 allocator for deterministic fixed-size blocks backed by a compile-time static array. Allocation and freeing use a singly linked free list, so the allocator fast path does not scan the pool or call the C heap. It checks exact payload pointers, max-alignment, double frees, guard bytes touching both ends of each block, state signatures, allocation exhaustion, and free-list integrity. Blocks are cleared when freed and again when allocated, so one user cannot read another's data. Statistics track free/used blocks, high-water usage, allocation failures, invalid frees, and detected corruption.

## Run

```sh
make test
make negative
```

The test program covers initialization, aligned unique allocations, exhaustion, block reuse, invalid and repeated frees, one-byte overruns on both sides, clearing, four competing threads, metrics, and allocator invariants. The negative gate compiles nine broken allocators, including one that hands out the same block twice, and confirms that a check rejects each one. The missing-lock case depends on thread timing. See `docs/validation.log` and `docs/negative_gate.log` for captured runs.

This is a host-side teaching model, not a safety-certified or MISRA-compliant allocator. It uses a C11 atomic spin lock; an embedded port must replace it with a suitable bounded platform critical section and validate interrupt/task usage. Guard bytes detect overwrites next to a block when it is freed or validated, not arbitrary memory corruption. A write through a stale pointer is cleared, not reported. Guards and clearing take time proportional to the fixed block size. Pointer provenance and invalid-pointer checks cannot make arbitrary hostile pointers safe in C. No heap fallback, variable-size allocation, coalescing, or real-time WCET certification is provided. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
