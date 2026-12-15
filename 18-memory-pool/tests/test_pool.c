#include "memory_pool.h"

#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>

#define CHECK(condition) do { \
    if (!(condition)) { \
        (void)fprintf(stderr, "CHECK failed at %s:%d: %s\n", \
                      __FILE__, __LINE__, #condition); \
        return EXIT_FAILURE; \
    } \
} while (0)

int main(void)
{
    CHECK(pool_block_size() == POOL_BLOCK_BYTES);
    CHECK(pool_alloc() == NULL);
    CHECK(pool_init() == POOL_OK);
    CHECK(pool_validate() == POOL_OK);

    void *blocks[POOL_BLOCK_COUNT];
    for (size_t index = 0u; index < POOL_BLOCK_COUNT; ++index) {
        blocks[index] = pool_alloc();
        CHECK(blocks[index] != NULL);
        CHECK((uintptr_t)blocks[index] % _Alignof(max_align_t) == 0u);
        for (size_t prior = 0u; prior < index; ++prior) {
            CHECK(blocks[index] != blocks[prior]);
        }
    }
    CHECK(pool_alloc() == NULL);
    CHECK(pool_validate() == POOL_OK);

    pool_stats_t stats;
    CHECK(pool_get_stats(&stats) == POOL_OK);
    CHECK(stats.capacity_blocks == POOL_BLOCK_COUNT);
    CHECK(stats.free_blocks == 0u);
    CHECK(stats.used_blocks == POOL_BLOCK_COUNT);
    CHECK(stats.high_water_blocks == POOL_BLOCK_COUNT);
    CHECK(stats.allocation_failures == 1u);

    CHECK(pool_free(blocks[POOL_BLOCK_COUNT / 2u]) == POOL_OK);
    CHECK(pool_free(blocks[POOL_BLOCK_COUNT / 2u]) == POOL_ERR_DOUBLE_FREE);
    CHECK(pool_free((unsigned char *)blocks[0] + 1u) == POOL_ERR_INVALID_POINTER);
    int outside = 0;
    CHECK(pool_free(&outside) == POOL_ERR_INVALID_POINTER);
    void *reused = pool_alloc();
    CHECK(reused == blocks[POOL_BLOCK_COUNT / 2u]);
    CHECK(pool_validate() == POOL_OK);

    CHECK(pool_free(reused) == POOL_OK);
    for (size_t index = 0u; index < POOL_BLOCK_COUNT; ++index) {
        if (index != POOL_BLOCK_COUNT / 2u) {
            CHECK(pool_free(blocks[index]) == POOL_OK);
        }
    }
    CHECK(pool_validate() == POOL_OK);
    CHECK(pool_get_stats(&stats) == POOL_OK);
    CHECK(stats.free_blocks == POOL_BLOCK_COUNT);
    CHECK(stats.used_blocks == 0u);
    CHECK(stats.high_water_blocks == POOL_BLOCK_COUNT);
    CHECK(stats.invalid_frees == 3u);
    puts("PASS: pool lifecycle, alignment, uniqueness, exhaustion, reuse, invalid frees, metrics");
    return EXIT_SUCCESS;
}
