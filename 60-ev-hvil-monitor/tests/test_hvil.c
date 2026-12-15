#include "hvil_monitor.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define EXPECT(test_name, condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", test_name, __LINE__); \
        return 1; \
    } \
} while (0)

static void setup_healthy(HvilMonitor *m, uint32_t *time_us, uint8_t *level) {
    unsigned i;
    (void)hvil_init(m, 500U, 100U, 3000U);
    *time_us = 0U;
    *level = 0U;
    for (i = 0; i < 5U; ++i) {
        hvil_on_edge(m, *time_us, *level);
        *time_us += 500U;
        *level ^= 1U;
    }
    hvil_on_edge(m, *time_us, *level);
    *time_us += 500U;
    *level ^= 1U;
}

static int test_debounce_and_edge_tolerance(void) {
    HvilMonitor m;
    uint32_t t;
    uint8_t level;
    setup_healthy(&m, &t, &level);
    EXPECT("healthy after qualified waveform", m.state == HVIL_HEALTHY);
    /* Insert an extra edge 101 us after a real edge, then keep the real cadence. */
    hvil_on_edge(&m, t, level);
    hvil_on_edge(&m, t + 500U, (uint8_t)(level ^ 1U));
    hvil_on_edge(&m, t + 601U, level);
    EXPECT("short-period EMI rejected", m.rejected_edges == 1U);
    EXPECT("EMI did not clear healthy state", m.state == HVIL_HEALTHY);
    hvil_on_edge(&m, t + 1000U, level);
    hvil_on_edge(&m, t + 1500U, (uint8_t)(level ^ 1U));
    EXPECT("real edge accepted after EMI", m.last_valid_edge_us == t + 1500U);
    EXPECT("monitor remains healthy", m.state == HVIL_HEALTHY);
    return 0;
}

static int test_break_within_ten_ms(void) {
    HvilMonitor m;
    uint32_t t;
    uint8_t level;
    uint32_t break_time;
    setup_healthy(&m, &t, &level);
    break_time = t - 500U;
    hvil_poll(&m, break_time + 3001U);
    EXPECT("loop break detected", m.state == HVIL_BROKEN);
    EXPECT("break flagged under 10 ms", (uint32_t)(break_time + 3001U - break_time) <= 10000U);
    EXPECT("anchor cleared after break", !m.has_anchor);
    return 0;
}

static int test_emi_burst_cannot_mask_break(void) {
    HvilMonitor m;
    uint32_t t;
    uint8_t level;
    unsigned i;
    setup_healthy(&m, &t, &level);
    hvil_poll(&m, t - 500U + 3001U);
    EXPECT("break before EMI burst", m.state == HVIL_BROKEN);
    t = t - 500U + 3100U;
    for (i = 0; i < 100U; ++i) {
        hvil_on_edge(&m, t, (uint8_t)(i & 1U));
        hvil_poll(&m, t);
        t += 100U;
    }
    EXPECT("EMI burst remains rejected", m.state != HVIL_HEALTHY);
    EXPECT("EMI produced rejected edges", m.rejected_edges > 0U);
    return 0;
}

static int test_recovery_after_reconnected_loop(void) {
    HvilMonitor m;
    uint32_t t;
    uint8_t level;
    unsigned i;
    setup_healthy(&m, &t, &level);
    hvil_poll(&m, t - 500U + 3001U);
    EXPECT("initial break", m.state == HVIL_BROKEN);
    t += 5000U;
    for (i = 0; i < 5U; ++i) {
        hvil_on_edge(&m, t, level);
        t += 500U;
        level ^= 1U;
    }
    EXPECT("requalified after reconnect", m.state == HVIL_HEALTHY);
    return 0;
}

static int test_timer_wraparound(void) {
    HvilMonitor m;
    uint32_t t = UINT32_MAX - 1200U;
    unsigned i;
    uint8_t level = 0U;
    EXPECT("initialization", hvil_init(&m, 500U, 100U, 3000U));
    for (i = 0; i < 6U; ++i) {
        hvil_on_edge(&m, t, level);
        t += 500U;
        level ^= 1U;
    }
    EXPECT("wraparound qualified", m.state == HVIL_HEALTHY);
    hvil_poll(&m, t + 3001U);
    EXPECT("wraparound break timeout", m.state == HVIL_BROKEN);
    return 0;
}

int main(int argc, char **argv) {
    int (*tests[])(void) = {test_debounce_and_edge_tolerance, test_break_within_ten_ms,
                            test_emi_burst_cannot_mask_break, test_recovery_after_reconnected_loop,
                            test_timer_wraparound};
    const char *names[] = {"debounce", "break_timeout", "emi_stall", "recovery", "timer_wrap"};
    size_t count = sizeof(tests) / sizeof(tests[0]);
    size_t i;
    if (argc == 2 && strcmp(argv[1], "--emi-only") == 0) {
        if (test_emi_burst_cannot_mask_break() != 0) return EXIT_FAILURE;
        puts("PASS: EMI cannot mask a broken loop");
        return EXIT_SUCCESS;
    }
    for (i = 0; i < count; ++i) {
        if (tests[i]() != 0) return EXIT_FAILURE;
        printf("PASS: %s\n", names[i]);
    }
    return EXIT_SUCCESS;
}
