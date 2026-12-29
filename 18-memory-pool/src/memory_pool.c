#include "memory_pool.h"

#include <stdalign.h>
#include <stdatomic.h>
#include <string.h>

#define POOL_INDEX_NONE UINT32_MAX
#define POOL_GUARD_BYTES alignof(max_align_t)
#define POOL_GUARD_VALUE 0xA5u
#define POOL_FREE_STATE UINT32_C(0x46524545)
#define POOL_USED_STATE UINT32_C(0x55534544)

_Static_assert(POOL_BLOCK_COUNT < UINT32_MAX, "block count must fit index/sentinel");
_Static_assert(POOL_BLOCK_BYTES % alignof(max_align_t) == 0,
               "payload size must be a multiple of max_align_t alignment");

/* Both guards touch the payload with no padding between, so a one-byte overwrite on either
 * side is seen. */
typedef struct {
    uint32_t next_free;
    uint32_t state;
    _Alignas(max_align_t) unsigned char head_guard[POOL_GUARD_BYTES];
    unsigned char payload[POOL_BLOCK_BYTES];
    unsigned char tail_guard[POOL_GUARD_BYTES];
} pool_block_t;

_Static_assert(offsetof(pool_block_t, payload) == offsetof(pool_block_t, head_guard) + POOL_GUARD_BYTES,
               "head guard must touch the payload");
_Static_assert(offsetof(pool_block_t, tail_guard) == offsetof(pool_block_t, payload) + POOL_BLOCK_BYTES,
               "tail guard must touch the payload");
_Static_assert(offsetof(pool_block_t, payload) % alignof(max_align_t) == 0, "payload must be aligned");

static pool_block_t g_blocks[POOL_BLOCK_COUNT];
static uint32_t g_free_head = POOL_INDEX_NONE;
static bool g_initialized = false;
/* A non-recursive spin lock makes host tests deterministic across threads.
 * Embedded ports should replace this with a platform critical section. */
static atomic_flag g_lock = ATOMIC_FLAG_INIT;
static pool_stats_t g_stats;

static void lock_pool(void)
{
    while (atomic_flag_test_and_set_explicit(&g_lock, memory_order_acquire)) {
        /* bounded only by other users releasing the short critical section */
    }
}

static void unlock_pool(void)
{
    atomic_flag_clear_explicit(&g_lock, memory_order_release);
}

static void saturating_increment(uint32_t *value)
{
    if (*value < UINT32_MAX) {
        ++(*value);
    }
}

static bool block_guards_valid(const pool_block_t *block)
{
    for (size_t i = 0u; i < POOL_GUARD_BYTES; ++i) {
        if (block->head_guard[i] != POOL_GUARD_VALUE || block->tail_guard[i] != POOL_GUARD_VALUE) {
            return false;
        }
    }
    return true;
}

static void initialize_block(uint32_t index, uint32_t next_index)
{
    pool_block_t *block = &g_blocks[index];
    memset(block->head_guard, POOL_GUARD_VALUE, sizeof(block->head_guard));
    block->next_free = next_index;
    block->state = POOL_FREE_STATE;
    memset(block->payload, 0, sizeof(block->payload));
    memset(block->tail_guard, POOL_GUARD_VALUE, sizeof(block->tail_guard));
}

pool_result_t pool_init(void)
{
    lock_pool();
    for (uint32_t index = 0u; index < (uint32_t)POOL_BLOCK_COUNT; ++index) {
        uint32_t next_index = (index + 1u < (uint32_t)POOL_BLOCK_COUNT)
                            ? index + 1u : POOL_INDEX_NONE;
        initialize_block(index, next_index);
    }
    g_free_head = 0u;
    g_stats.capacity_blocks = POOL_BLOCK_COUNT;
    g_stats.free_blocks = POOL_BLOCK_COUNT;
    g_stats.used_blocks = 0u;
    g_stats.high_water_blocks = 0u;
    g_stats.allocation_failures = 0u;
    g_stats.invalid_frees = 0u;
    g_stats.detected_corruptions = 0u;
    g_initialized = true;
    unlock_pool();
    return POOL_OK;
}

void *pool_alloc(void)
{
    void *result = NULL;
    lock_pool();
    if (!g_initialized) {
        unlock_pool();
        return NULL;
    }
    if (g_free_head == POOL_INDEX_NONE) {
        saturating_increment(&g_stats.allocation_failures);
        unlock_pool();
        return NULL;
    }
    if (g_free_head >= (uint32_t)POOL_BLOCK_COUNT) {
        saturating_increment(&g_stats.detected_corruptions);
        unlock_pool();
        return NULL;
    }

    uint32_t index = g_free_head;
    pool_block_t *block = &g_blocks[index];
    if (!block_guards_valid(block) || block->state != POOL_FREE_STATE) {
        saturating_increment(&g_stats.detected_corruptions);
        unlock_pool();
        return NULL;
    }
    if (block->next_free != POOL_INDEX_NONE
            && block->next_free >= (uint32_t)POOL_BLOCK_COUNT) {
        saturating_increment(&g_stats.detected_corruptions);
        unlock_pool();
        return NULL;
    }
    g_free_head = block->next_free;
    block->next_free = POOL_INDEX_NONE;
    block->state = POOL_USED_STATE;
    /* Clear anything written through a stale pointer while the block was free. */
    memset(block->payload, 0, sizeof(block->payload));
    --g_stats.free_blocks;
    ++g_stats.used_blocks;
    if (g_stats.used_blocks > g_stats.high_water_blocks) {
        g_stats.high_water_blocks = g_stats.used_blocks;
    }
    result = block->payload;
    unlock_pool();
    return result;
}

pool_result_t pool_free(void *pointer)
{
    if (pointer == NULL) {
        return POOL_ERR_INVALID_POINTER;
    }
    lock_pool();
    if (!g_initialized) {
        unlock_pool();
        return POOL_ERR_NOT_INITIALIZED;
    }
    uintptr_t address = (uintptr_t)pointer;
    uintptr_t first_payload = (uintptr_t)g_blocks[0].payload;
    size_t stride = sizeof(pool_block_t);
    if (address < first_payload) {
        saturating_increment(&g_stats.invalid_frees);
        unlock_pool();
        return POOL_ERR_INVALID_POINTER;
    }
    uintptr_t offset = address - first_payload;
    if (offset % stride != 0u || offset / stride >= POOL_BLOCK_COUNT) {
        saturating_increment(&g_stats.invalid_frees);
        unlock_pool();
        return POOL_ERR_INVALID_POINTER;
    }
    uint32_t index = (uint32_t)(offset / stride);
    pool_block_t *block = &g_blocks[index];
    pool_result_t result;
    if (!block_guards_valid(block)) {
        saturating_increment(&g_stats.detected_corruptions);
        result = POOL_ERR_CORRUPT;
    } else if (block->state != POOL_USED_STATE && block->state != POOL_FREE_STATE) {
        saturating_increment(&g_stats.detected_corruptions);
        result = POOL_ERR_CORRUPT;
    } else if (block->state == POOL_FREE_STATE) {
        saturating_increment(&g_stats.invalid_frees);
        result = POOL_ERR_DOUBLE_FREE;
    } else if (g_free_head != POOL_INDEX_NONE
               && g_free_head >= (uint32_t)POOL_BLOCK_COUNT) {
        saturating_increment(&g_stats.detected_corruptions);
        result = POOL_ERR_CORRUPT;
    } else {
        memset(block->payload, 0, sizeof(block->payload));
        block->state = POOL_FREE_STATE;
        block->next_free = g_free_head;
        g_free_head = index;
        --g_stats.used_blocks;
        ++g_stats.free_blocks;
        result = POOL_OK;
    }
    unlock_pool();
    return result;
}

pool_result_t pool_validate(void)
{
    lock_pool();
    if (!g_initialized) {
        unlock_pool();
        return POOL_ERR_NOT_INITIALIZED;
    }
    bool seen[POOL_BLOCK_COUNT] = { false };
    uint32_t cursor = g_free_head;
    size_t traversed = 0u;
    while (cursor != POOL_INDEX_NONE) {
        if (cursor >= (uint32_t)POOL_BLOCK_COUNT || traversed >= POOL_BLOCK_COUNT
                || seen[cursor]) {
            saturating_increment(&g_stats.detected_corruptions);
            unlock_pool();
            return POOL_ERR_CORRUPT;
        }
        const pool_block_t *block = &g_blocks[cursor];
        if (!block_guards_valid(block) || block->state != POOL_FREE_STATE) {
            saturating_increment(&g_stats.detected_corruptions);
            unlock_pool();
            return POOL_ERR_CORRUPT;
        }
        seen[cursor] = true;
        ++traversed;
        cursor = block->next_free;
    }
    size_t free_count = 0u;
    size_t used_count = 0u;
    for (uint32_t index = 0u; index < (uint32_t)POOL_BLOCK_COUNT; ++index) {
        const pool_block_t *block = &g_blocks[index];
        if (!block_guards_valid(block)) {
            saturating_increment(&g_stats.detected_corruptions);
            unlock_pool();
            return POOL_ERR_CORRUPT;
        }
        if (block->state == POOL_FREE_STATE) {
            if (!seen[index]) {
                saturating_increment(&g_stats.detected_corruptions);
                unlock_pool();
                return POOL_ERR_CORRUPT;
            }
            ++free_count;
        } else if (block->state == POOL_USED_STATE) {
            if (seen[index]) {
                saturating_increment(&g_stats.detected_corruptions);
                unlock_pool();
                return POOL_ERR_CORRUPT;
            }
            ++used_count;
        } else {
            saturating_increment(&g_stats.detected_corruptions);
            unlock_pool();
            return POOL_ERR_CORRUPT;
        }
    }
    if (free_count != g_stats.free_blocks || used_count != g_stats.used_blocks
            || free_count + used_count != POOL_BLOCK_COUNT) {
        saturating_increment(&g_stats.detected_corruptions);
        unlock_pool();
        return POOL_ERR_CORRUPT;
    }
    unlock_pool();
    return POOL_OK;
}

pool_result_t pool_get_stats(pool_stats_t *stats)
{
    if (stats == NULL) {
        return POOL_ERR_INVALID_POINTER;
    }
    lock_pool();
    if (!g_initialized) {
        unlock_pool();
        return POOL_ERR_NOT_INITIALIZED;
    }
    *stats = g_stats;
    unlock_pool();
    return POOL_OK;
}

size_t pool_block_size(void)
{
    return POOL_BLOCK_BYTES;
}
