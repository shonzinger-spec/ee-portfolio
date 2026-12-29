#include "memory_pool.h"

#include <pthread.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define CHECK(condition) do { \
    if (!(condition)) { \
        (void)fprintf(stderr, "CHECK failed at %s:%d: %s\n", \
                      __FILE__, __LINE__, #condition); \
        return EXIT_FAILURE; \
    } \
} while (0)

/* Write one byte outside a block, as a buggy caller would. The address goes through an
 * integer so the compiler cannot reject the deliberate overrun. */
static void stray_write(void *block, ptrdiff_t offset)
{
    volatile unsigned char *target =
        (volatile unsigned char *)((uintptr_t)block + (uintptr_t)offset);
    *target = (unsigned char)(*target ^ 0xffu);
}

static int test_overruns_are_detected(void)
{
    const ptrdiff_t offsets[] = {-1, -4, -(ptrdiff_t)_Alignof(max_align_t),
                                 POOL_BLOCK_BYTES, POOL_BLOCK_BYTES + 3};
    for (size_t i = 0u; i < sizeof offsets / sizeof offsets[0]; ++i) {
        pool_stats_t stats;
        CHECK(pool_init() == POOL_OK);
        void *block = pool_alloc();
        CHECK(block != NULL);
        stray_write(block, offsets[i]);
        CHECK(pool_validate() == POOL_ERR_CORRUPT);
        CHECK(pool_free(block) == POOL_ERR_CORRUPT);
        CHECK(pool_get_stats(&stats) == POOL_OK);
        CHECK(stats.detected_corruptions == 2u && stats.invalid_frees == 0u);
        stray_write(block, offsets[i]); /* repair */
        CHECK(pool_validate() == POOL_OK);
    }
    /* The first byte or two before the head guard belong to the state word. */
    CHECK(pool_init() == POOL_OK);
    void *block = pool_alloc();
    bool reported = false;
    for (ptrdiff_t k = 1; k <= 16; ++k) {
        stray_write(block, -(ptrdiff_t)_Alignof(max_align_t) - k);
        if (pool_validate() == POOL_ERR_CORRUPT) {
            CHECK(pool_free(block) == POOL_ERR_CORRUPT); /* not reported as a double free */
            reported = true;
        }
        stray_write(block, -(ptrdiff_t)_Alignof(max_align_t) - k);
        if (reported) {
            break;
        }
    }
    CHECK(reported);
    return EXIT_SUCCESS;
}

static int test_blocks_are_cleared(void)
{
    static const unsigned char zeros[POOL_BLOCK_BYTES];
    CHECK(pool_init() == POOL_OK);
    unsigned char *block = pool_alloc();
    CHECK(block != NULL);
    memset(block, 0x5a, POOL_BLOCK_BYTES);
    CHECK(pool_free(block) == POOL_OK);
    CHECK(memcmp(block, zeros, POOL_BLOCK_BYTES) == 0); /* static storage, still readable */
    block[3] = 0x77u;                                   /* write after free */
    CHECK(pool_alloc() == block);
    CHECK(memcmp(block, zeros, POOL_BLOCK_BYTES) == 0);
    return EXIT_SUCCESS;
}

enum { THREADS = 4, ROUNDS = 50000 };

static void *hammer(void *argument)
{
    const unsigned char tag = *(const unsigned char *)argument;
    for (int round = 0; round < ROUNDS; ++round) {
        unsigned char *block = pool_alloc();
        if (block == NULL) {
            continue;
        }
        memset(block, tag, POOL_BLOCK_BYTES);
        for (size_t i = 0u; i < POOL_BLOCK_BYTES; ++i) {
            if (block[i] != tag) {
                return argument; /* another thread owns the same block */
            }
        }
        if (pool_free(block) != POOL_OK) {
            return argument;
        }
    }
    return NULL;
}

static int test_threads_never_share_a_block(void)
{
    static unsigned char tags[THREADS];
    pthread_t threads[THREADS];
    pool_stats_t stats;
    bool failed = false;
    CHECK(pool_init() == POOL_OK);
    for (size_t i = 0u; i < THREADS; ++i) {
        tags[i] = (unsigned char)(i + 1u);
        CHECK(pthread_create(&threads[i], NULL, hammer, &tags[i]) == 0);
    }
    for (size_t i = 0u; i < THREADS; ++i) {
        void *result = NULL;
        CHECK(pthread_join(threads[i], &result) == 0);
        failed = failed || result != NULL;
    }
    CHECK(!failed);
    CHECK(pool_validate() == POOL_OK);
    CHECK(pool_get_stats(&stats) == POOL_OK);
    CHECK(stats.used_blocks == 0u && stats.free_blocks == POOL_BLOCK_COUNT);
    return EXIT_SUCCESS;
}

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
    CHECK(test_overruns_are_detected() == EXIT_SUCCESS);
    CHECK(test_blocks_are_cleared() == EXIT_SUCCESS);
    CHECK(test_threads_never_share_a_block() == EXIT_SUCCESS);
    puts("PASS: pool lifecycle, uniqueness, exhaustion, reuse, invalid frees, overruns, clearing, threads");
    return EXIT_SUCCESS;
}
