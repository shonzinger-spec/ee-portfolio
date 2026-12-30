#include "hvil_monitor.h"

#include <stddef.h>

bool hvil_init(HvilMonitor *monitor, uint32_t expected_half_period_us,
               uint32_t period_tolerance_us, uint32_t break_timeout_us, uint32_t now_us) {
    if (monitor == NULL || expected_half_period_us == 0U ||
        period_tolerance_us >= expected_half_period_us ||
        break_timeout_us > UINT32_MAX / 2U ||
        break_timeout_us < 4U * ((uint64_t)expected_half_period_us + period_tolerance_us)) {
        return false;
    }
    monitor->expected_half_period_us = expected_half_period_us;
    monitor->period_tolerance_us = period_tolerance_us;
    monitor->break_timeout_us = break_timeout_us;
    monitor->last_confirmed_us = now_us;
    monitor->last_edge_us = now_us;
    monitor->valid_edges = 0U;
    monitor->rejected_edges = 0U;
    monitor->valid_streak = 0U;
    monitor->last_level = 0U;
    monitor->has_anchor = false;
    monitor->state = HVIL_UNQUALIFIED;
    return true;
}

void hvil_poll(HvilMonitor *monitor, uint32_t now_us) {
    uint32_t elapsed;
    if (monitor == NULL || monitor->state == HVIL_BROKEN) {
        return;
    }
    /* Unsigned subtraction handles a 32-bit microsecond timer rollover. */
    elapsed = (uint32_t)(now_us - monitor->last_confirmed_us);
    if (elapsed > UINT32_MAX - monitor->break_timeout_us) {
        return; /* now_us was read just before the newest edge arrived */
    }
    if (elapsed > monitor->break_timeout_us) {
        monitor->state = HVIL_BROKEN;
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
    uint8_t needed;
    if (monitor == NULL || level > 1U) {
        return;
    }
    hvil_poll(monitor, timestamp_us);
    if (!monitor->has_anchor) {
        monitor->has_anchor = true;
        monitor->last_edge_us = timestamp_us;
        monitor->last_level = level;
        return;
    }

    delta = (uint32_t)(timestamp_us - monitor->last_edge_us);
    low = monitor->expected_half_period_us - monitor->period_tolerance_us;
    high = monitor->expected_half_period_us + monitor->period_tolerance_us;
    period_ok = delta >= low && delta <= high;
    polarity_ok = level != monitor->last_level;
    /* Every edge, good or bad, is the reference for the next interval. */
    monitor->last_edge_us = timestamp_us;
    monitor->last_level = level;
    if (!period_ok || !polarity_ok) {
        monitor->rejected_edges++;
        monitor->valid_streak = 0U;
        return;
    }

    monitor->valid_edges++;
    if (monitor->valid_streak < HVIL_RECOVER_INTERVALS) {
        monitor->valid_streak++;
    }
    /* One well-timed noise pulse is not evidence of a closed loop: only a full run is. */
    needed = monitor->state == HVIL_BROKEN ? HVIL_RECOVER_INTERVALS : HVIL_CONFIRM_INTERVALS;
    if (monitor->valid_streak >= needed) {
        monitor->last_confirmed_us = timestamp_us;
        monitor->state = HVIL_HEALTHY;
    }
}
