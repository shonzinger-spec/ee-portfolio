#include "hvil_monitor.h"

#include <stdio.h>

int main(void) {
    HvilMonitor monitor;
    uint32_t now = 0U;
    uint8_t level = 0U;
    unsigned i;
    (void)hvil_init(&monitor, 500U, 100U, 3000U);
    puts("time_us,state,accepted_edges,rejected_edges");
    for (i = 0; i < 35U; ++i) {
        /* Simulated connector-chain waveform with a break after 10 ms. */
        if (now <= 10000U) {
            hvil_on_edge(&monitor, now, level);
            level ^= 1U;
        }
        now += 500U;
        hvil_poll(&monitor, now);
        printf("%u,%u,%u,%u\n", now, (unsigned)monitor.state,
               (unsigned)monitor.valid_edges, (unsigned)monitor.rejected_edges);
    }
    return 0;
}
