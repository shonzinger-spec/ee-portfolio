/* host_main.c - host harness for the ESC firmware template.
 *
 * Compiles the unmodified firmware/esc.c with a no-op esc_hw_commit and
 * prints a machine-readable trace consumed by main.py:
 *   CFG <pwm_ticks> <dead_ticks>
 *   TABLE <step> <u> <v> <w>
 *   SECTOR <sector> <step>
 *   TICK <t> <step> <hi0 hi1 hi2> <lo0 lo1 lo2> <fw>     (one PWM period, RUN 50%)
 *   DUTY <pct> <on_ticks>                                  (duty sweep)
 *   BRAKE <t> <hi0 hi1 hi2> <lo0 lo1 lo2> <fw>             (one period, BRAKE)
 */
#include <stdio.h>
#include "esc.h"

void esc_hw_commit(const esc_gates_t *g)
{
    (void)g;   /* on target: write TIMx->CCR + gate GPIO ODR */
}

static void print_gates(const char *tag, int t, const esc_gates_t *g)
{
    printf("%s %d %d %d%d%d %d%d%d %d\n", tag, t, g->step,
           g->hi[0], g->hi[1], g->hi[2],
           g->lo[0], g->lo[1], g->lo[2], g->freewheel);
}

int main(void)
{
    esc_gates_t g;

    printf("CFG %d %d\n", ESC_PWM_TICKS, ESC_DEAD_TICKS);

    for (int s = 0; s < ESC_STEPS; s++)
        printf("TABLE %d %d %d %d\n", s, ESC_COMM_TABLE[s][0],
               ESC_COMM_TABLE[s][1], ESC_COMM_TABLE[s][2]);

    for (int s = 0; s < 6; s++)
        printf("SECTOR %d %d\n", s, esc_comm_step((int8_t)s));

    /* two full PWM periods, RUN at 50% duty, sector 1 (step 1: U high,
     * W low) - two periods so the period-wrap lo->hi edge is traced too */
    esc_init();
    for (int t = 0; t < 2 * ESC_PWM_TICKS; t++) {
        esc_update(1, 50, ESC_RUN, (uint8_t)t, &g);
        print_gates("TICK", t, &g);
    }

    /* duty sweep on sector 1 */
    for (int p = 0; p <= 100; p += 25) {
        esc_init();
        int on_ticks = 0;
        for (int t = 0; t < ESC_PWM_TICKS; t++) {
            esc_update(1, (uint8_t)p, ESC_RUN, (uint8_t)t, &g);
            if (g.hi[0])
                on_ticks++;
        }
        printf("DUTY %d %d\n", p, on_ticks);
    }

    /* one period of BRAKE */
    esc_init();
    for (int t = 0; t < ESC_PWM_TICKS; t++) {
        esc_update(1, 0, ESC_BRAKE, (uint8_t)t, &g);
        print_gates("BRAKE", t, &g);
    }

    return 0;
}
