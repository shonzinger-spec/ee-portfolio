#ifndef HVIL_MONITOR_H
#define HVIL_MONITOR_H

#include <stdbool.h>
#include <stdint.h>

/* Consecutive correctly timed, alternating intervals needed to confirm the signal. */
#define HVIL_CONFIRM_INTERVALS 3U
/* A reported break clears only after this longer run. */
#define HVIL_RECOVER_INTERVALS 8U

typedef enum {
    HVIL_UNQUALIFIED = 0, /* start-up only: not yet confirmed, not yet timed out */
    HVIL_HEALTHY,
    HVIL_BROKEN
} HvilState;

typedef struct {
    uint32_t expected_half_period_us;
    uint32_t period_tolerance_us;
    uint32_t break_timeout_us;
    uint32_t last_confirmed_us; /* start time, then the last edge that confirmed the signal */
    uint32_t last_edge_us;
    uint32_t valid_edges;
    uint32_t rejected_edges;
    uint8_t valid_streak;
    uint8_t last_level;
    bool has_anchor;
    HvilState state;
} HvilMonitor;

/*
 * Start monitoring at now_us. The break timeout runs from here, so a loop that is
 * already open is reported. It must be at least four of the longest accepted half
 * periods (time to find and confirm a signal) and at most UINT32_MAX / 2.
 */
bool hvil_init(HvilMonitor *monitor, uint32_t expected_half_period_us,
               uint32_t period_tolerance_us, uint32_t break_timeout_us, uint32_t now_us);
void hvil_on_edge(HvilMonitor *monitor, uint32_t timestamp_us, uint8_t level);
/* Call regularly from one context; do not let an edge interrupt it part-way. */
void hvil_poll(HvilMonitor *monitor, uint32_t now_us);

#endif
