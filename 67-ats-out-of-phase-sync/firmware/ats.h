/* ats.h - data-center Automatic Transfer Switch (ATS) safety logic
 * TEMPLATE: digital phase-matching / out-of-phase interlock for
 * open-transition transfer between utility and backup generator.
 *
 * Hardware abstraction: ats_hw_commit() is the only touch point of the
 * real MCU.  On a target it drives the contactor GPIOs (utility /
 * generator) and the ADC-trigger; in the host harness
 * (test_host/host_main.c) it is a no-op because the switch state is
 * read directly from the ats_t struct.
 *
 * This is a firmware TEMPLATE: no MCU was run, no ATS hardware was
 * exercised, and nothing here is a safety-compliance claim.
 */
#ifndef ATS_H
#define ATS_H

#define ATS_FS            8000.0   /* voltage ADC sample rate [Hz] */
#define ATS_NOM_F         60.0     /* nominal line frequency [Hz] */
#define ATS_FREQ_LO       58.0     /* sync band low [Hz] */
#define ATS_FREQ_HI       62.0     /* sync band high [Hz] */
#define ATS_MAX_PHASE_DEG 15.0     /* max |phase difference| for transfer [deg] */
#define ATS_V_MIN         0.90     /* per-unit peak window, low */
#define ATS_V_MAX         1.10     /* per-unit peak window, high */
#define ATS_PU_PEAK       325.0    /* 1.0 pu = 230 Vrms line peak [V] */
#define ATS_DEAD_SAMPLES  40       /* break-before-make dead time, 5 ms @ 8 kHz */

typedef enum { ATS_UTILITY = 0, ATS_OPEN = 1, ATS_GEN = 2 } ats_sw_t;

typedef struct {
    double prev_u, prev_g;            /* previous samples */
    double zc_u, zc_u_prev;           /* last two rising zero-crossings, utility [s] */
    double zc_g, zc_g_prev;           /* last two rising zero-crossings, generator [s] */
    int    have_u, have_g;            /* >= 1 crossing seen */
    int    have_period_u, have_period_g;
    double freq_u, freq_g;            /* from last full period [Hz] */
    double amp_u, amp_g;              /* peak |V| of last full period [V] */
    double peak_u, peak_g;            /* running peak since last crossing */
    ats_sw_t sw;                      /* contactor state */
    long   dead_left;                 /* break-before-make countdown [samples] */
    int    last_dec;                  /* 1 = ALLOW, 0 = BLOCK */
    char   reason[16];                /* "OK"/"NO_SYNC"/"FREQ"/"PHASE"/"VOLT" */
} ats_t;

void   ats_init(ats_t *a);
void   ats_sample(ats_t *a, double u, double g, long n);  /* one ADC tick */
int    ats_sync_ok(const ats_t *a, const char **reason);  /* phase-match check */
double ats_phase_deg(const ats_t *a);                     /* gen vs utility [deg] */
double ats_freq(const ats_t *a, int ch);                  /* ch: 0=utility 1=gen */
void   ats_poll(ats_t *a, int request_transfer);          /* interlock + BBM machine */
void   ats_hw_commit(const ats_t *a);                     /* target: contactor GPIO */

#endif
