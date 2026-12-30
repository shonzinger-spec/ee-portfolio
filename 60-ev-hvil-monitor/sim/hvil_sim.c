#include "hvil_monitor.h"

#include <stdio.h>

/* 1 kHz loop polled every 100 us: one 50 us glitch at 5.1 ms, wire cut after the 10 ms
 * edge, then isolated 500 us noise pulses every 2.9 ms on the open wire. */
int main(void) {
    static const uint32_t extra_edges[] = {5100U, 5150U, 11400U, 11900U,
                                           14300U, 14800U, 17200U, 17700U};
    const size_t extra_count = sizeof(extra_edges) / sizeof(extra_edges[0]);
    HvilMonitor monitor;
    uint32_t now;
    uint8_t level = 0U;
    size_t next = 0U;
    if (!hvil_init(&monitor, 500U, 100U, 3000U, 0U)) {
        return 1;
    }
    puts("time_us,state,accepted_edges,rejected_edges");
    for (now = 0U; now <= 20000U; now += 50U) {
        bool edge = now <= 10000U && now % 500U == 0U;
        if (next < extra_count && now == extra_edges[next]) {
            edge = true;
            next++;
        }
        if (edge) {
            hvil_on_edge(&monitor, now, level);
            level ^= 1U;
        }
        if (now % 100U == 0U) {
            hvil_poll(&monitor, now);
            printf("%u,%u,%u,%u\n", (unsigned)now, (unsigned)monitor.state,
                   (unsigned)monitor.valid_edges, (unsigned)monitor.rejected_edges);
        }
    }
    return 0;
}
