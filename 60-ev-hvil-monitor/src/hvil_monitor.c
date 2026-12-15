#include "hvil_monitor.h"

#include <stddef.h>

bool hvil_init(HvilMonitor *monitor, uint32_t expected_half_period_us,
               uint32_t period_tolerance_us, uint32_t break_timeout_us) {
    if (monitor == NULL || expected_half_period_us == 0U ||
        period_tolerance_us >= expected_half_period_us ||
        break_timeout_us < 2U * expected_half_period_us) {
        return false;
    }
    monitor->expected_half_period_us = expected_half_period_us;
    monitor->period_tolerance_us = period_tolerance_us;
    monitor->break_timeout_us = break_timeout_us;
    monitor->last_valid_edge_us = 0U;
    monitor->last_candidate_edge_us = 0U;
    monitor->valid_edges = 0U;
    monitor->rejected_edges = 0U;
    monitor->valid_streak = 0U;
    monitor->last_valid_level = 0U;
    monitor->last_candidate_level = 0U;
    monitor->has_anchor = false;
    monitor->state = HVIL_UNQUALIFIED;
    return true;
}

void hvil_poll(HvilMonitor *monitor, uint32_t now_us) {
    uint32_t elapsed;
    if (monitor == NULL || !monitor->has_anchor) {
        return;
    }
    /* Unsigned subtraction handles a 32-bit microsecond timer rollover. */
    elapsed = (uint32_t)(now_us - monitor->last_valid_edge_us);
    if (elapsed > monitor->break_timeout_us) {
        if (monitor->state == HVIL_HEALTHY) {
            monitor->state = HVIL_BROKEN;
        }
        monitor->valid_streak = 0U;
        monitor->has_anchor = false;
    }
}

void hvil_on_edge(HvilMonitor *monitor, uint32_t timestamp_us, uint8_t level) {
    uint32_t delta;
    uint32_t low;
    uint32_t high;
    bool period_ok;
    bool polarity_ok;
    if (monitor == NULL || level > 1U) {
        return;
    }
    hvil_poll(monitor, timestamp_us);
    if (!monitor->has_anchor) {
        monitor->has_anchor = true;
        monitor->last_candidate_edge_us = timestamp_us;
        monitor->last_candidate_level = level;
        monitor->last_valid_edge_us = timestamp_us;
        monitor->last_valid_level = level;
        monitor->valid_streak = 0U;
        return;
    }

    delta = (uint32_t)(timestamp_us - monitor->last_candidate_edge_us);
    low = monitor->expected_half_period_us - monitor->period_tolerance_us;
    high = monitor->expected_half_period_us + monitor->period_tolerance_us;
    period_ok = delta >= low && delta <= high;
    polarity_ok = level != monitor->last_candidate_level;
    /* Track every capture for debounce timing, but never refresh the valid-edge watchdog. */
    monitor->last_candidate_edge_us = timestamp_us;
    monitor->last_candidate_level = level;
    if (!period_ok || !polarity_ok) {
        /* Glitches do not move the valid-edge time, so a burst cannot mask a break. */
        monitor->rejected_edges++;
        monitor->valid_streak = 0U;
        return;
    }

    monitor->last_valid_edge_us = timestamp_us;
    monitor->last_valid_level = level;
    monitor->valid_edges++;
    if (monitor->valid_streak < UINT8_MAX) {
        monitor->valid_streak++;
    }
    /* Require three correctly spaced alternating transitions after the anchor. */
    if (monitor->valid_streak >= 3U) {
        monitor->state = HVIL_HEALTHY;
    }
}
