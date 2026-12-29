#ifndef MEMORY_POOL_H
#define MEMORY_POOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef POOL_BLOCK_COUNT
#define POOL_BLOCK_COUNT 32u
#endif
#ifndef POOL_BLOCK_BYTES
#define POOL_BLOCK_BYTES 32u /* must be a multiple of the alignment of max_align_t */
#endif

#if POOL_BLOCK_COUNT == 0
#error "POOL_BLOCK_COUNT must be greater than zero"
#endif
#if POOL_BLOCK_COUNT > UINT32_MAX
#error "POOL_BLOCK_COUNT exceeds index representation"
#endif
#if POOL_BLOCK_BYTES == 0
#error "POOL_BLOCK_BYTES must be greater than zero"
#endif

typedef enum {
    POOL_OK = 0,
    POOL_ERR_NOT_INITIALIZED,
    POOL_ERR_EMPTY,
    POOL_ERR_INVALID_POINTER,
    POOL_ERR_DOUBLE_FREE,
    POOL_ERR_CORRUPT
} pool_result_t;

typedef struct {
    size_t capacity_blocks;
    size_t free_blocks;
    size_t used_blocks;
    size_t high_water_blocks;
    uint32_t allocation_failures;
    uint32_t invalid_frees;
    uint32_t detected_corruptions;
} pool_stats_t;

/* Initialize the fixed pool. Calling again resets all pool state. */
pool_result_t pool_init(void);
/* Allocate one aligned, zeroed fixed-size block; returns NULL if unavailable/corrupt. */
void *pool_alloc(void);
/* Clear and free only a pointer returned by pool_alloc; report invalid/double frees. */
pool_result_t pool_free(void *pointer);
/* Validate guards, states, and complete acyclic free-list membership. */
pool_result_t pool_validate(void);
/* Copy current counters to caller-owned storage. */
pool_result_t pool_get_stats(pool_stats_t *stats);
/* Expose payload size without exposing allocator internals. */
size_t pool_block_size(void);

#endif
