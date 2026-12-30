#include "hvil_monitor.h"

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

#define EXPECT(test_name, condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", test_name, __LINE__); \
        return 1; \
    } \
} while (0)

typedef struct {
    HvilMonitor m;
    uint32_t t; /* time of the latest edge */
    uint8_t level;
} Loop;

static void edge(Loop *l, uint32_t after_us) {
    l->t += after_us;
    l->level ^= 1U;
    hvil_on_edge(&l->m, l->t, l->level);
}

static void clean(Loop *l, unsigned edges) {
    while (edges-- > 0U) edge(l, 500U);
}

static Loop healthy(uint32_t start) {
    Loop l = {.t = start, .level = 0U};
    (void)hvil_init(&l.m, 500U, 100U, 3000U, start);
    clean(&l, 6U);
    return l;
}

static int test_qualification(void) {
    Loop l = {.t = 0U, .level = 0U};
    EXPECT("initialization", hvil_init(&l.m, 500U, 100U, 3000U, 0U));
    clean(&l, 3U);
    EXPECT("two intervals do not qualify", l.m.state == HVIL_UNQUALIFIED);
    clean(&l, 1U);
    EXPECT("three intervals qualify", l.m.state == HVIL_HEALTHY);
    EXPECT("no rejected edges", l.m.rejected_edges == 0U && l.m.valid_edges == 3U);
    return 0;
}

static int test_interval_limits(void) {
    static const struct { uint32_t gap; bool ok; } cases[] = {
        {399U, false}, {400U, true}, {600U, true}, {601U, false}};
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        Loop l = healthy(0U);
        uint32_t before = l.m.rejected_edges;
        edge(&l, cases[i].gap);
        EXPECT("interval limits are inclusive", (l.m.rejected_edges == before) == cases[i].ok);
    }
    return 0;
}

static int test_level_must_alternate(void) {
    Loop l = healthy(0U);
    hvil_on_edge(&l.m, l.t + 500U, l.level);
    EXPECT("repeated level rejected", l.m.rejected_edges == 1U);
    hvil_on_edge(&l.m, l.t + 1000U, 2U);
    EXPECT("impossible level ignored", l.m.last_edge_us == l.t + 500U);
    return 0;
}

static int test_glitch_does_not_trip(void) {
    /* A 50 us pulse at every position inside one half period. */
    for (uint32_t at = 1U; at < 450U; ++at) {
        Loop l = healthy(0U);
        uint32_t base = l.t;
        edge(&l, at);
        edge(&l, 50U);
        l.t = base;
        for (unsigned i = 0; i < 8U; ++i) {
            edge(&l, 500U);
            EXPECT("one glitch leaves the loop healthy", l.m.state == HVIL_HEALTHY);
        }
        EXPECT("glitch was rejected", l.m.rejected_edges >= 2U);
    }
    return 0;
}

static int test_break_timeout_boundary(void) {
    Loop l = healthy(0U);
    hvil_poll(&l.m, l.t + 3000U);
    EXPECT("still healthy at the timeout", l.m.state == HVIL_HEALTHY);
    hvil_poll(&l.m, l.t + 3001U);
    EXPECT("break reported just after the timeout", l.m.state == HVIL_BROKEN);
    return 0;
}

static int test_open_at_power_up(void) {
    HvilMonitor m;
    EXPECT("initialization", hvil_init(&m, 500U, 100U, 3000U, 70000U));
    hvil_poll(&m, 73000U);
    EXPECT("start-up time allowed", m.state == HVIL_UNQUALIFIED);
    hvil_poll(&m, 73001U);
    EXPECT("loop open at power-up is reported", m.state == HVIL_BROKEN);
    return 0;
}

static int test_noise_from_power_up(void) {
    Loop l = {.t = 0U, .level = 0U};
    EXPECT("initialization", hvil_init(&l.m, 500U, 100U, 3000U, 0U));
    for (unsigned i = 0; i < 40U; ++i) edge(&l, 100U);
    EXPECT("noise alone at power-up is reported", l.m.state == HVIL_BROKEN);
    return 0;
}

static int test_noise_cannot_hide_a_break(void) {
    /* Fast burst, then isolated pulses and pairs whose width matches a half period. */
    for (unsigned pulses = 0; pulses < 3U; ++pulses) {
        Loop l = healthy(0U);
        uint32_t cut = l.t;
        while (l.m.state == HVIL_HEALTHY && l.t - cut < 1000000U) {
            edge(&l, pulses == 0U ? 100U : 900U);
            for (unsigned i = 0; i < pulses; ++i) edge(&l, 500U);
        }
        EXPECT("noise cannot hide a break", l.m.state == HVIL_BROKEN && l.t - cut <= 10000U);
    }
    return 0;
}

static uint32_t next_random(uint32_t *seed) {
    *seed = *seed * 1664525U + 1013904223U;
    return *seed >> 16;
}

static int test_random_noise_after_a_break(void) {
    /* Edges at random gaps on a cut wire. Report how often detection misses 10 ms. */
    static const uint32_t mean_gap[] = {5000U, 1000U, 500U, 333U, 200U};
    uint32_t seed = 60U;
    for (size_t r = 0; r < sizeof(mean_gap) / sizeof(mean_gap[0]); ++r) {
        unsigned late = 0U;
        for (unsigned trial = 0; trial < 10000U; ++trial) {
            Loop l = healthy(0U);
            uint32_t cut = l.t;
            /* Geometric gaps in 20 us steps; the monitor is polled by every edge and at 10 ms. */
            for (;;) {
                uint32_t gap = 20U;
                while (next_random(&seed) % mean_gap[r] >= 20U) gap += 20U;
                if (l.t + gap - cut > 10000U) break;
                edge(&l, gap);
            }
            /* Late, or reported and then wrongly cleared by the noise. */
            hvil_poll(&l.m, cut + 10000U);
            if (l.m.state != HVIL_BROKEN) late++;
        }
        printf("  random noise %5u edges/s: %u of 10000 cut wires not reported at 10 ms\n",
               (unsigned)(1000000U / mean_gap[r]), late);
        EXPECT("random noise rarely hides a break", late <= 200U);
    }
    return 0;
}

static int test_recovery(void) {
    Loop l = healthy(0U);
    hvil_poll(&l.m, l.t + 3001U);
    EXPECT("initial break", l.m.state == HVIL_BROKEN);
    edge(&l, 5000U);
    clean(&l, 7U);
    hvil_poll(&l.m, l.t);
    EXPECT("seven intervals do not clear a break", l.m.state == HVIL_BROKEN);
    clean(&l, 1U);
    EXPECT("requalified after reconnect", l.m.state == HVIL_HEALTHY);
    hvil_poll(&l.m, l.t + 3000U);
    EXPECT("timeout restarts from the new signal", l.m.state == HVIL_HEALTHY);
    return 0;
}

static int test_poll_time_read_before_edge(void) {
    Loop l = healthy(0U);
    hvil_poll(&l.m, l.t - 1U);
    hvil_poll(&l.m, l.t - 3000U);
    EXPECT("older poll time is not a break", l.m.state == HVIL_HEALTHY);
    return 0;
}

static int test_timer_wraparound(void) {
    for (uint32_t before = 0U; before <= 6000U; before += 250U) {
        Loop l = healthy(UINT32_MAX - before);
        EXPECT("qualified across wraparound", l.m.state == HVIL_HEALTHY);
        hvil_poll(&l.m, l.t + 3000U);
        EXPECT("no early break across wraparound", l.m.state == HVIL_HEALTHY);
        hvil_poll(&l.m, l.t + 3001U);
        EXPECT("break across wraparound", l.m.state == HVIL_BROKEN);
    }
    return 0;
}

static int test_configuration(void) {
    HvilMonitor m;
    EXPECT("null monitor", !hvil_init(NULL, 500U, 100U, 3000U, 0U));
    EXPECT("zero period", !hvil_init(&m, 0U, 0U, 3000U, 0U));
    EXPECT("tolerance as large as the period", !hvil_init(&m, 500U, 500U, 9000U, 0U));
    EXPECT("timeout too short to confirm", !hvil_init(&m, 500U, 100U, 2399U, 0U));
    EXPECT("shortest timeout", hvil_init(&m, 500U, 100U, 2400U, 0U));
    EXPECT("timeout too long for the timer", !hvil_init(&m, 500U, 100U, UINT32_MAX, 0U));
    EXPECT("period overflow", !hvil_init(&m, 2147483648U, 2147483647U, 2000000000U, 0U));
    hvil_poll(NULL, 0U);
    hvil_on_edge(NULL, 0U, 0U);
    return 0;
}

int main(void) {
    static const struct { int (*run)(void); const char *name; } tests[] = {
        {test_qualification, "qualification"},
        {test_interval_limits, "interval_limits"},
        {test_level_must_alternate, "alternating_level"},
        {test_glitch_does_not_trip, "single_glitch"},
        {test_break_timeout_boundary, "break_timeout"},
        {test_open_at_power_up, "open_at_power_up"},
        {test_noise_from_power_up, "noise_at_power_up"},
        {test_noise_cannot_hide_a_break, "noise_after_break"},
        {test_random_noise_after_a_break, "random_noise_after_break"},
        {test_recovery, "recovery"},
        {test_poll_time_read_before_edge, "poll_race"},
        {test_timer_wraparound, "timer_wrap"},
        {test_configuration, "configuration"}};
    for (size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); ++i) {
        if (tests[i].run() != 0) return EXIT_FAILURE;
        printf("PASS: %s\n", tests[i].name);
    }
    return EXIT_SUCCESS;
}
