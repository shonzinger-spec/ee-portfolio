/* Host trace driver: runs a scripted 3 s scenario (10 ms steps) through the real
 * pump_controller_step() and prints inputs and controller outputs as CSV. */
#include "pump_controller.h"
#include <stdio.h>

int main(void)
{
    PumpConfig config = {300u, 3700u, 400u, 20u, 30u, 500u}; /* same as tests */
    PumpController c;
    PumpSensorFrame f = {PUMP_SENSOR_ALL, 0u, 1800u, 1810u, false, false, false, true, false, false};
    uint32_t t;

    if (!pump_controller_init(&c, &config, 0u)) return 1;
    puts("t_ms,pressure_a,pressure_b,bubble,run_request,reset_request,state,motor_enable,clamp_closed,alarm_latched,fault");
    for (t = 10u; t <= 3000u; t += 10u) {
        /* stimulus script */
        f.run_request = (t >= 100u && t < 1000u) || (t >= 2300u); /* run, stop for reset, run again */
        f.pressure_a_counts = (uint16_t)(1800u + (t < 600u ? t / 3u : 200u) );   /* ramp then hold */
        f.pressure_b_counts = (uint16_t)(f.pressure_a_counts + 10u);
        f.bubble_a = (t >= 800u && t < 1000u);                    /* bubble burst */
        f.reset_request = (t >= 1100u && t < 1900u);              /* operator reset press */
        if (t >= 2600u) f.pressure_b_counts = (uint16_t)(f.pressure_a_counts + 600u); /* transducer B drifts away */
        pump_controller_step(&c, &f, t);
        printf("%u,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d\n", (unsigned)t, f.pressure_a_counts, f.pressure_b_counts,
               f.bubble_a || f.bubble_b, f.run_request, f.reset_request, (int)c.state,
               c.outputs.motor_enable, c.outputs.clamp_closed, c.outputs.alarm_latched, (int)c.outputs.fault);
    }
    return 0;
}
