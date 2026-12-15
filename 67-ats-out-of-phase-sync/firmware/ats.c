/* ats.c - ATS out-of-phase sync interlock (host-compilable template).
 *
 * Per ADC tick: rising zero-crossing detection with linear interpolation
 * on both voltage channels, per-period frequency and peak amplitude, and
 * the phase angle difference  phase = (zc_g - zc_u) * f_u * 360  wrapped
 * to [-180, 180) deg.  ats_poll() implements the interlock: an
 * open-transition transfer request is ALLOWed only when both channels
 * have a measured period, both frequencies are inside the sync band,
 * |phase| <= ATS_MAX_PHASE_DEG and both peak voltages are in the
 * per-unit window; otherwise it is BLOCKed and the utility contactor
 * stays closed.  On ALLOW the transfer is break-before-make: the utility
 * contactor opens, ATS_DEAD_SAMPLES ticks pass with both open, then the
 * generator contactor closes - the two are never closed together.
 */
#include <math.h>
#include <string.h>

#include "ats.h"

void ats_init(ats_t *a)
{
    memset(a, 0, sizeof *a);
    a->sw = ATS_UTILITY;
    a->last_dec = 0;
    strcpy(a->reason, "INIT");
}

static void on_crossing(ats_t *a, int ch, double tc)
{
    if (ch == 0) {
        if (a->have_u) {
            a->zc_u_prev = a->zc_u;
            a->have_period_u = 1;
            a->freq_u = 1.0 / (tc - a->zc_u_prev);
            a->amp_u = a->peak_u;
        }
        a->zc_u = tc;
        a->have_u = 1;
        a->peak_u = 0.0;
    } else {
        if (a->have_g) {
            a->zc_g_prev = a->zc_g;
            a->have_period_g = 1;
            a->freq_g = 1.0 / (tc - a->zc_g_prev);
            a->amp_g = a->peak_g;
        }
        a->zc_g = tc;
        a->have_g = 1;
        a->peak_g = 0.0;
    }
}

void ats_sample(ats_t *a, double u, double g, long n)
{
    double t = (double)n / ATS_FS;

    /* rising zero-crossing, linear interpolation between samples */
    if (a->prev_u < 0.0 && u >= 0.0 && u != a->prev_u) {
        double frac = -a->prev_u / (u - a->prev_u);
        on_crossing(a, 0, t - (1.0 - frac) / ATS_FS);
    }
    if (a->prev_g < 0.0 && g >= 0.0 && g != a->prev_g) {
        double frac = -a->prev_g / (g - a->prev_g);
        on_crossing(a, 1, t - (1.0 - frac) / ATS_FS);
    }

    double au = fabs(u), ag = fabs(g);
    if (au > a->peak_u) a->peak_u = au;
    if (ag > a->peak_g) a->peak_g = ag;

    a->prev_u = u;
    a->prev_g = g;
}

double ats_phase_deg(const ats_t *a)
{
    if (!a->have_period_u || !a->have_u || !a->have_g)
        return 0.0;
    double ph = fmod((a->zc_g - a->zc_u) * a->freq_u * 360.0, 360.0);
    if (ph >= 180.0)
        ph -= 360.0;
    return ph;
}

double ats_freq(const ats_t *a, int ch)
{
    return ch == 0 ? a->freq_u : a->freq_g;
}

int ats_sync_ok(const ats_t *a, const char **reason)
{
    if (!a->have_period_u || !a->have_period_g) {
        *reason = "NO_SYNC";
        return 0;
    }
    if (a->freq_u < ATS_FREQ_LO || a->freq_u > ATS_FREQ_HI ||
        a->freq_g < ATS_FREQ_LO || a->freq_g > ATS_FREQ_HI) {
        *reason = "FREQ";
        return 0;
    }
    if (fabs(ats_phase_deg(a)) > ATS_MAX_PHASE_DEG) {
        *reason = "PHASE";
        return 0;
    }
    double pu = a->amp_u / ATS_PU_PEAK;
    double pg = a->amp_g / ATS_PU_PEAK;
    if (pu < ATS_V_MIN || pu > ATS_V_MAX ||
        pg < ATS_V_MIN || pg > ATS_V_MAX) {
        *reason = "VOLT";
        return 0;
    }
    *reason = "OK";
    return 1;
}

void ats_poll(ats_t *a, int request_transfer)
{
    if (request_transfer && a->sw == ATS_UTILITY) {
        const char *r = "INIT";
        if (ats_sync_ok(a, &r)) {
            a->sw = ATS_OPEN;               /* break before make */
            a->dead_left = ATS_DEAD_SAMPLES;
            a->last_dec = 1;
            strcpy(a->reason, "OK");
        } else {
            a->last_dec = 0;
            strncpy(a->reason, r, sizeof(a->reason) - 1);
            a->reason[sizeof(a->reason) - 1] = '\0';
        }
    } else if (a->sw == ATS_OPEN) {
        if (a->dead_left > 0)
            a->dead_left--;
        if (a->dead_left == 0)
            a->sw = ATS_GEN;                /* make after break */
    }
}

/* ats_hw_commit() is defined by the board layer (host harness on the
 * host, contactor GPIO driver on target) - see ats.h.  On target it
 * writes the contactor ODR from a->sw:
 *   ATS_UTILITY -> utility closed, generator open
 *   ATS_OPEN    -> both open (dead time)
 *   ATS_GEN     -> utility open, generator closed
 */
