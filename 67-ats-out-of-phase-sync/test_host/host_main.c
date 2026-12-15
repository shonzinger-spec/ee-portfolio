/* host_main.c - host harness for the ATS firmware template.
 *
 * Compiles the unmodified firmware/ats.c with a no-op ats_hw_commit and
 * drives one deterministic scenario from argv:
 *
 *   host_ats <f_u Hz> <f_g Hz> <phase_deg> <amp_u pu> <amp_g pu>
 *            <n_samples> <request_at sample>
 *
 * u(n) = amp_u*ATS_PU_PEAK*sin(2*pi*f_u*n/ATS_FS)
 * g(n) = amp_g*ATS_PU_PEAK*sin(2*pi*f_g*n/ATS_FS + phase)
 *
 * Prints a machine-readable trace consumed by main.py:
 *   CFG <fs> <nom_f> <max_phase> <dead_samples>
 *   ZC U|G <tc seconds>
 *   FREQ U|G <hz>
 *   AMP U|G <pu>
 *   PHASE <deg>
 *   CMD <ALLOW|BLOCK> <reason> <at sample>
 *   SW <UTILITY|OPEN|GEN> <at sample>
 *   TICK <n> <sw> <u_closed> <g_closed>
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#include "ats.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

void ats_hw_commit(const ats_t *a)
{
    (void)a;   /* on target: write contactor GPIO ODR */
}

static const char *sw_name(ats_sw_t s)
{
    return s == ATS_UTILITY ? "UTILITY" : s == ATS_OPEN ? "OPEN" : "GEN";
}

int main(int argc, char **argv)
{
    if (argc != 8) {
        fprintf(stderr, "usage: %s f_u f_g phase_deg amp_u amp_g n request_at\n",
                argv[0]);
        return 2;
    }
    double f_u = atof(argv[1]);
    double f_g = atof(argv[2]);
    double phase = atof(argv[3]) * M_PI / 180.0;
    double amp_u = atof(argv[4]) * ATS_PU_PEAK;
    double amp_g = atof(argv[5]) * ATS_PU_PEAK;
    long n_samples = atol(argv[6]);
    long request_at = atol(argv[7]);

    printf("CFG %g %g %g %d\n", ATS_FS, ATS_NOM_F, ATS_MAX_PHASE_DEG,
           ATS_DEAD_SAMPLES);

    ats_t a;
    ats_init(&a);
    ats_sw_t prev_sw = a.sw;
    for (long n = 0; n < n_samples; n++) {
        double t = (double)n / ATS_FS;
        double u = amp_u * sin(2.0 * M_PI * f_u * t);
        double g = amp_g * sin(2.0 * M_PI * f_g * t + phase);
        double zc_u_before = a.zc_u, zc_g_before = a.zc_g;
        ats_sample(&a, u, g, n);
        if (a.zc_u != zc_u_before) {
            if (a.have_period_u)
                printf("FREQ U %.6f\nZC U %.8f\nAMP U %.6f\n",
                       a.freq_u, a.zc_u, a.amp_u / ATS_PU_PEAK);
            else
                printf("ZC U %.8f\n", a.zc_u);
        }
        if (a.zc_g != zc_g_before) {
            if (a.have_period_g)
                printf("FREQ G %.6f\nZC G %.8f\nAMP G %.6f\n",
                       a.freq_g, a.zc_g, a.amp_g / ATS_PU_PEAK);
            else
                printf("ZC G %.8f\n", a.zc_g);
        }
        if ((a.zc_u != zc_u_before || a.zc_g != zc_g_before) &&
            a.have_period_u && a.have_period_g)
            printf("PHASE %.6f\n", ats_phase_deg(&a));
        ats_poll(&a, n == request_at ? 1 : 0);
        if (n == request_at)
            printf("CMD %s %s %ld\n", a.last_dec ? "ALLOW" : "BLOCK",
                   a.reason, n);
        if (a.sw != prev_sw) {
            printf("SW %s %ld\n", sw_name(a.sw), n);
            prev_sw = a.sw;
        }
        printf("TICK %ld %s %d %d\n", n, sw_name(a.sw),
               a.sw == ATS_UTILITY ? 1 : 0, a.sw == ATS_GEN ? 1 : 0);
    }
    return 0;
}
