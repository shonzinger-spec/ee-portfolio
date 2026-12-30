#include "pump_controller.h"

static void enter_safe(PumpController *controller, PumpFault fault)
{
    if (controller->state != PUMP_STATE_SAFE_SHUTDOWN) {
        controller->state = PUMP_STATE_SAFE_SHUTDOWN;
        controller->outputs.fault = fault;
        controller->reset_released = false;
    }
    controller->run_released = false;
    controller->outputs.motor_enable = false;
    controller->outputs.clamp_closed = true;
    controller->outputs.alarm_latched = true;
    controller->reset_timer_active = false;
}

static bool config_valid(const PumpConfig *config)
{
    if (config == 0) {
        return false;
    }
    if (config->pressure_min_counts >= config->pressure_max_counts) {
        return false;
    }
    if (config->pressure_max_counts > PUMP_ADC_MAX_COUNTS) {
        return false;
    }
    if (config->pressure_disagreement_counts == 0u ||
        config->sensor_stale_limit_ms == 0u ||
        config->watchdog_trip_ms == 0u || config->reset_stable_ms == 0u) {
        return false;
    }
    if (config->sensor_stale_limit_ms >= 50u || config->watchdog_trip_ms >= 50u) {
        return false;
    }
    return true;
}

static bool frame_sensors_safe(const PumpController *controller,
                               const PumpSensorFrame *frame,
                               PumpFault *fault)
{
    uint16_t difference;

    if (frame == 0) {
        *fault = PUMP_FAULT_INVALID_FRAME;
        return false;
    }
    if ((frame->valid_mask & PUMP_SENSOR_ALL) != PUMP_SENSOR_ALL) {
        *fault = PUMP_FAULT_INVALID_FRAME;
        return false;
    }
    if ((frame->valid_mask & (uint8_t)~PUMP_SENSOR_ALL) != 0u) {
        *fault = PUMP_FAULT_INVALID_FRAME;
        return false;
    }
    if (frame->sensor_age_ms > controller->config.sensor_stale_limit_ms) {
        *fault = PUMP_FAULT_SENSOR_STALE;
        return false;
    }
    if (!frame->watchdog_ok) {
        *fault = PUMP_FAULT_WATCHDOG;
        return false;
    }
    if (frame->bubble_a || frame->bubble_b) {
        *fault = PUMP_FAULT_BUBBLE;
        return false;
    }
    if (frame->leak_detected) {
        *fault = PUMP_FAULT_LEAK;
        return false;
    }
    if (frame->pressure_a_counts < controller->config.pressure_min_counts ||
        frame->pressure_a_counts > controller->config.pressure_max_counts ||
        frame->pressure_b_counts < controller->config.pressure_min_counts ||
        frame->pressure_b_counts > controller->config.pressure_max_counts) {
        *fault = PUMP_FAULT_PRESSURE_RANGE;
        return false;
    }
    difference = (frame->pressure_a_counts >= frame->pressure_b_counts)
        ? (uint16_t)(frame->pressure_a_counts - frame->pressure_b_counts)
        : (uint16_t)(frame->pressure_b_counts - frame->pressure_a_counts);
    if (difference > controller->config.pressure_disagreement_counts) {
        *fault = PUMP_FAULT_PRESSURE_DISAGREEMENT;
        return false;
    }
    return true;
}

bool pump_controller_init(PumpController *controller, const PumpConfig *config,
                          uint32_t now_ms)
{
    if (controller == 0) {
        return false;
    }
    controller->config.pressure_min_counts = 0u;
    controller->config.pressure_max_counts = 0u;
    controller->config.pressure_disagreement_counts = 0u;
    controller->config.sensor_stale_limit_ms = 0u;
    controller->config.watchdog_trip_ms = 0u;
    controller->config.reset_stable_ms = 0u;
    controller->state = PUMP_STATE_SAFE_SHUTDOWN;
    controller->outputs.motor_enable = false;
    controller->outputs.clamp_closed = true;
    controller->outputs.alarm_latched = true;
    controller->outputs.fault = PUMP_FAULT_INVALID_CONFIGURATION;
    controller->last_step_ms = now_ms;
    controller->reset_stable_since_ms = 0u;
    controller->reset_timer_active = false;
    controller->reset_released = false;
    controller->run_released = false;
    controller->initialized = false;

    if (!config_valid(config)) {
        return false;
    }
    controller->config = *config;
    controller->state = PUMP_STATE_IDLE;
    controller->outputs.fault = PUMP_FAULT_NONE;
    controller->outputs.alarm_latched = false;
    controller->last_step_ms = now_ms;
    controller->initialized = true;
    return true;
}

void pump_controller_force_safe(PumpController *controller, PumpFault fault)
{
    if (controller == 0) {
        return;
    }
    if (fault == PUMP_FAULT_NONE) {
        fault = PUMP_FAULT_INVALID_FRAME;
    }
    enter_safe(controller, fault);
}

void pump_controller_step(PumpController *controller, const PumpSensorFrame *frame,
                          uint32_t now_ms)
{
    PumpFault fault = PUMP_FAULT_NONE;
    uint32_t elapsed_ms;
    bool step_missed;

    if (controller == 0) {
        return;
    }
    if (!controller->initialized) {
        enter_safe(controller, PUMP_FAULT_INVALID_CONFIGURATION);
        return;
    }
    elapsed_ms = now_ms - controller->last_step_ms;
    step_missed = elapsed_ms > controller->config.watchdog_trip_ms;
    if (controller->state == PUMP_STATE_RUN && step_missed) {
        controller->last_step_ms = now_ms;
        enter_safe(controller, PUMP_FAULT_WATCHDOG);
        return;
    }
    controller->last_step_ms = now_ms;

    if (controller->state == PUMP_STATE_SAFE_SHUTDOWN) {
        if (frame != 0 && !frame->reset_request) {
            controller->reset_released = true;
        }
        if (step_missed) {
            /* Nothing was observed during the gap, so the stable period starts again. */
            controller->reset_timer_active = false;
        }
        if (controller->reset_released && frame != 0 && frame->reset_request && !frame->run_request &&
            frame_sensors_safe(controller, frame, &fault)) {
            if (!controller->reset_timer_active) {
                controller->reset_timer_active = true;
                controller->reset_stable_since_ms = now_ms;
            } else if ((uint32_t)(now_ms - controller->reset_stable_since_ms) >=
                       controller->config.reset_stable_ms) {
                controller->state = PUMP_STATE_IDLE;
                controller->outputs.fault = PUMP_FAULT_NONE;
                controller->outputs.alarm_latched = false;
                controller->outputs.motor_enable = false;
                controller->outputs.clamp_closed = true;
                controller->reset_timer_active = false;
            }
        } else {
            controller->reset_timer_active = false;
        }
        return;
    }

    if (!frame_sensors_safe(controller, frame, &fault)) {
        enter_safe(controller, fault);
        return;
    }
    if (!frame->run_request) {
        controller->run_released = true;
    } else if (controller->state == PUMP_STATE_IDLE && step_missed) {
        controller->run_released = false; /* require a request made while being watched */
    }
    if (frame->run_request && controller->run_released) {
        controller->state = PUMP_STATE_RUN;
        controller->outputs.motor_enable = true;
        controller->outputs.clamp_closed = false;
    } else {
        controller->state = PUMP_STATE_IDLE;
        controller->outputs.motor_enable = false;
        controller->outputs.clamp_closed = true;
    }
}
