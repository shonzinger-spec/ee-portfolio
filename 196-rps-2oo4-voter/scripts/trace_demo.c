/* Drives the project's rps_evaluate() with a scripted 1 ms scenario and prints a CSV trace.
 * Scenario inputs are scripted; every state/vote/fault column is computed by rps_evaluate(). */
#include "rps_2oo4.h"

#include <stdio.h>
#include <string.h>

static const rps_config_t config = { 800u, 200u, 100u, 100u, 10u };

int main(void)
{
    rps_input_t in;
    rps_state_t st;
    uint32_t t;
    size_t i;

    rps_initialize(&st);
    printf("t_ms,p0,p1,p2,p3,f0,f1,f2,f3,valid_mask,reset_req,scram,p_votes,f_votes,p_fault_mask,f_fault_mask,reason_mask\n");
    for (t = 0u; t <= 2400u; ++t) {
        (void)memset(&in, 0, sizeof(in));
        in.valid_mask = 0x0fu;
        for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
            in.pressure_raw[i] = (uint16_t)(500u + 4u * (uint16_t)i);
            in.flow_raw[i] = (uint16_t)(600u + 3u * (uint16_t)i);
            in.last_update_ms[i] = t;
        }
        /* 100 ms: reset pressed to leave the start-up trip. */
        if (t >= 100u && t < 110u) { in.manual_reset_request = true; }
        /* 300-500 ms: channel 0 pressure sensor spike (one vote, flagged faulty). */
        if (t >= 300u && t < 500u) { in.pressure_raw[0] = 1000u; }
        /* 700-900 ms: flow channel 3 drops out (invalid) -> still 3 plausible channels. */
        if (t >= 700u && t < 900u) { in.valid_mask = 0x07u; }
        /* 1000 ms onward: genuine pressure excursion on channels 1 and 2 (ramps to 900). */
        if (t >= 1000u && t < 1700u) {
            uint16_t ramp = (uint16_t)(t < 1100u ? 500u + 4u * (t - 1000u) : 900u);
            in.pressure_raw[1] = ramp;
            in.pressure_raw[2] = (uint16_t)(ramp + 10u);
        }
        /* 1300 ms: reset requested while the condition persists (must be ignored). */
        if (t >= 1300u && t < 1310u) { in.manual_reset_request = true; }
        /* 2000 ms: reset requested after the excursion has cleared. */
        if (t >= 2000u && t < 2010u) { in.manual_reset_request = true; }
        (void)rps_evaluate(&config, &in, t, &st);
        printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d,%d,%u,%u,%u,%u,%u\n", (unsigned)t,
               in.pressure_raw[0], in.pressure_raw[1], in.pressure_raw[2], in.pressure_raw[3],
               in.flow_raw[0], in.flow_raw[1], in.flow_raw[2], in.flow_raw[3],
               in.valid_mask, in.manual_reset_request ? 1 : 0, st.scram_latched ? 1 : 0,
               st.pressure_votes, st.flow_votes, st.pressure_fault_mask, st.flow_fault_mask,
               st.trip_reason_mask);
    }
    return 0;
}
