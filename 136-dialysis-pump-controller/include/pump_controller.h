#ifndef PUMP_CONTROLLER_H
#define PUMP_CONTROLLER_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    PUMP_STATE_IDLE = 0,
    PUMP_STATE_RUN = 1,
    PUMP_STATE_SAFE_SHUTDOWN = 2
} PumpState;

typedef enum {
    PUMP_FAULT_NONE = 0,
    PUMP_FAULT_INVALID_CONFIGURATION,
    PUMP_FAULT_INVALID_FRAME,
    PUMP_FAULT_SENSOR_STALE,
    PUMP_FAULT_WATCHDOG,
    PUMP_FAULT_BUBBLE,
    PUMP_FAULT_PRESSURE_RANGE,
    PUMP_FAULT_PRESSURE_DISAGREEMENT,
    PUMP_FAULT_LEAK
} PumpFault;

enum {
    PUMP_SENSOR_BUBBLE_A = 1u << 0,
    PUMP_SENSOR_BUBBLE_B = 1u << 1,
    PUMP_SENSOR_PRESSURE_A = 1u << 2,
    PUMP_SENSOR_PRESSURE_B = 1u << 3,
    PUMP_SENSOR_LEAK = 1u << 4,
    PUMP_SENSOR_ALL = (1u << 5) - 1u,
    PUMP_ADC_MAX_COUNTS = 4095u
};

typedef struct {
    uint16_t pressure_min_counts;
    uint16_t pressure_max_counts;
    uint16_t pressure_disagreement_counts;
    uint16_t sensor_stale_limit_ms;
    uint16_t watchdog_trip_ms;
    uint16_t reset_stable_ms;
} PumpConfig;

typedef struct {
    uint8_t valid_mask;
    uint16_t sensor_age_ms;
    uint16_t pressure_a_counts;
    uint16_t pressure_b_counts;
    bool bubble_a;
    bool bubble_b;
    bool leak_detected;
    bool watchdog_ok;
    bool run_request;
    bool reset_request;
} PumpSensorFrame;

typedef struct {
    bool motor_enable;
    bool clamp_closed;
    bool alarm_latched;
    PumpFault fault;
} PumpOutputs;

typedef struct {
    PumpConfig config;
    PumpState state;
    PumpOutputs outputs;
    uint32_t last_step_ms;
    uint32_t reset_stable_since_ms;
    bool reset_timer_active;
    bool reset_released; /* reset seen off since the fault, so a new press can count */
    bool run_released;   /* run seen off while idle, so a new request can start the pump */
    bool initialized;
} PumpController;

bool pump_controller_init(PumpController *controller, const PumpConfig *config,
                          uint32_t now_ms);
void pump_controller_step(PumpController *controller, const PumpSensorFrame *frame,
                          uint32_t now_ms);
void pump_controller_force_safe(PumpController *controller, PumpFault fault);

#endif
