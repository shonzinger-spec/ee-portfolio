/* esc.c - six-step BLDC commutation with high-side PWM and active
 * freewheeling (synchronous rectification), dead time on every leg.
 *
 * RUN mode: the driven high phase gets PWM (hi on for duty ticks), its
 * complementary low-side FET is turned ON during the off-cycle so the
 * inductive phase current recirculates through the MOSFET channel
 * (R_ds_on) instead of the body diode - that is active freewheeling.
 * The return phase low-side is held on for the whole step.
 * BRAKE mode: all three low-side FETs on, phases shorted, current
 * recirculates through the windings and R_ds_on (active braking).
 * COAST: everything off.
 *
 * Template only - no hardware involved.
 */
#include "esc.h"

const int8_t ESC_COMM_TABLE[ESC_STEPS][ESC_PHASES] = {
    { 1, -1,  0},
    { 1,  0, -1},
    { 0,  1, -1},
    {-1,  1,  0},
    {-1,  0,  1},
    { 0, -1,  1},
};

static uint8_t s_hi[ESC_PHASES];
static uint8_t s_lo[ESC_PHASES];
static uint8_t s_dead[ESC_PHASES];   /* remaining dead-time ticks per leg */

void esc_init(void)
{
    for (int i = 0; i < ESC_PHASES; i++) {
        s_hi[i] = 0;
        s_lo[i] = 0;
        s_dead[i] = 0;
    }
}

int esc_comm_step(int8_t sector)
{
    int s = sector % ESC_STEPS;
    if (s < 0)
        s += ESC_STEPS;
    return s;
}

void esc_update(int8_t sector, uint8_t duty_pct, esc_mode_t mode,
                uint8_t tick, esc_gates_t *g)
{
    int step = esc_comm_step(sector);
    uint8_t t = (uint8_t)(tick % ESC_PWM_TICKS);
    uint8_t on = (uint8_t)(duty_pct * ESC_PWM_TICKS / 100);
    if (duty_pct > 100)
        duty_pct = 100;

    int hi_phase = 0, lo_phase = 0;
    for (int i = 0; i < ESC_PHASES; i++) {
        if (ESC_COMM_TABLE[step][i] > 0)
            hi_phase = i;
        if (ESC_COMM_TABLE[step][i] < 0)
            lo_phase = i;
    }

    uint8_t hi_des[ESC_PHASES] = {0, 0, 0};
    uint8_t lo_des[ESC_PHASES] = {0, 0, 0};

    if (mode == ESC_RUN) {
        hi_des[hi_phase] = (t < on) ? 1 : 0;   /* high-side PWM */
        if (t >= on)
            lo_des[hi_phase] = 1;               /* active freewheel, own leg */
        lo_des[lo_phase] = 1;                   /* return path held on */
    } else if (mode == ESC_BRAKE) {
        lo_des[0] = lo_des[1] = lo_des[2] = 1;  /* short all phases low */
    }
    /* ESC_COAST: leave everything off */

    /* per-leg gate resolution with dead time on BOTH edges */
    for (int i = 0; i < ESC_PHASES; i++) {
        uint8_t nh = hi_des[i];
        uint8_t nl = lo_des[i];
        if (nh && nl)
            nl = 0;                              /* shoot-through guard */
        if ((s_hi[i] && !nh && nl) || (s_lo[i] && !nl && nh))
            s_dead[i] = ESC_DEAD_TICKS;          /* transition: insert dead time */
        if (s_dead[i] > 0) {
            s_dead[i]--;
            nh = 0;
            nl = 0;                              /* both off during dead time */
        }
        s_hi[i] = g->hi[i] = nh;
        s_lo[i] = g->lo[i] = nl;
    }

    g->step = step;
    g->freewheel = (mode == ESC_BRAKE)
                   || (mode == ESC_RUN && t >= on && g->lo[hi_phase]);

    esc_hw_commit(g);
}
