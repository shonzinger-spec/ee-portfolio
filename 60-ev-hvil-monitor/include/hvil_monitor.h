#ifndef HVIL_MONITOR_H
#define HVIL_MONITOR_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    HVIL_UNQUALIFIED = 0,
    HVIL_HEALTHY,
    HVIL_BROKEN
} HvilState;

typedef struct {
    uint32_t expected_half_period_us;
    uint32_t period_tolerance_us;
    uint32_t break_timeout_us;
    uint32_t last_valid_edge_us;
    uint32_t last_candidate_edge_us;
    uint32_t valid_edges;
    uint32_t rejected_edges;
    uint8_t valid_streak;
    uint8_t last_valid_level;
    uint8_t last_candidate_level;
    bool has_anchor;
    HvilState state;
} HvilMonitor;

/* Defaults target a simulated 1 kHz square wave (500 us per edge). */
bool hvil_init(HvilMonitor *monitor, uint32_t expected_half_period_us,
               uint32_t period_tolerance_us, uint32_t break_timeout_us);
void hvil_on_edge(HvilMonitor *monitor, uint32_t timestamp_us, uint8_t level);
void hvil_poll(HvilMonitor *monitor, uint32_t now_us);

#endif
