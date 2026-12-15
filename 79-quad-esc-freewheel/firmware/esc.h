/* esc.h - quadcopter ESC firmware template: 3-phase PWM on hardware
 * timers with active freewheeling (synchronous rectification).
 *
 * Hardware abstraction: esc_hw_commit() is the only touch point of the
 * real MCU.  On a target (e.g. STM32 TIM1/TIM8) it writes the TIMx->CCR
 * compare registers and GPIO ODR for the six gate drivers; in the host
 * harness (test_host/host_main.c) it is a no-op because the gate vector
 * is read directly from the esc_gates_t struct.
 *
 * This is a firmware TEMPLATE: no hardware was run, nothing here is a
 * claim about a real ESC product or safety compliance.
 */
#ifndef ESC_H
#define ESC_H

#include <stdint.h>

#define ESC_PHASES     3     /* U, V, W */
#define ESC_STEPS      6     /* six-step commutation */
#define ESC_PWM_TICKS  100   /* timer ticks per PWM period (24 kHz @ 2.4 MHz timer) */
#define ESC_DEAD_TICKS 4     /* dead time inserted on every leg transition, in ticks */

typedef enum { ESC_COAST = 0, ESC_RUN = 1, ESC_BRAKE = 2 } esc_mode_t;

typedef struct {
    uint8_t hi[ESC_PHASES];   /* high-side gate drive per phase, 0/1 */
    uint8_t lo[ESC_PHASES];   /* low-side gate drive per phase, 0/1 */
    uint8_t freewheel;        /* 1 = synchronous rectification active this tick */
    int     step;             /* commutation step 0..5 */
} esc_gates_t;

/* Six-step table: each row is one step, entries are +1 (high-side driven),
 * -1 (low-side held on as the return path), 0 (floating phase). */
extern const int8_t ESC_COMM_TABLE[ESC_STEPS][ESC_PHASES];

void esc_init(void);
int  esc_comm_step(int8_t sector);   /* Hall/observer sector 0..5 -> step 0..5 */

/* Compute gate states for one timer tick.  duty_pct 0..100 is the
 * high-side PWM duty of the driven phase in RUN mode. */
void esc_update(int8_t sector, uint8_t duty_pct, esc_mode_t mode,
                uint8_t tick, esc_gates_t *g);

/* Target hook: push g to the timer compare registers / gate GPIOs. */
void esc_hw_commit(const esc_gates_t *g);

#endif /* ESC_H */
