#include "pump_controller.h"

#include <assert.h>
#include <stdio.h>

static PumpConfig safe_config(void)
{
    PumpConfig config = {300u, 3700u, 400u, 20u, 30u, 500u};
    return config;
}

static PumpSensorFrame healthy_frame(bool run_request)
{
    PumpSensorFrame frame = {PUMP_SENSOR_ALL, 0u, 1800u, 1810u,
                             false, false, false, true, run_request, false};
    return frame;
}

static void test_start_and_stop_interlocks(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    assert(!controller.outputs.motor_enable);
    assert(controller.outputs.clamp_closed);
    pump_controller_step(&controller, &frame, 10u);
    assert(controller.state == PUMP_STATE_RUN);
    assert(controller.outputs.motor_enable);
    assert(!controller.outputs.clamp_closed);
    frame.run_request = false;
    pump_controller_step(&controller, &frame, 20u);
    assert(controller.state == PUMP_STATE_IDLE);
    assert(!controller.outputs.motor_enable);
    assert(controller.outputs.clamp_closed);
}

static void test_bubble_and_leak_force_safe_outputs(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    pump_controller_step(&controller, &frame, 10u);
    frame.bubble_b = true;
    pump_controller_step(&controller, &frame, 20u);
    assert(controller.state == PUMP_STATE_SAFE_SHUTDOWN);
    assert(controller.outputs.fault == PUMP_FAULT_BUBBLE);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);
    assert(controller.outputs.alarm_latched);

    assert(pump_controller_init(&controller, &config, 30u));
    frame = healthy_frame(true);
    pump_controller_step(&controller, &frame, 40u);
    frame.leak_detected = true;
    pump_controller_step(&controller, &frame, 50u);
    assert(controller.outputs.fault == PUMP_FAULT_LEAK);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);
}

static void test_pressure_bounds_and_redundant_sensor_disagreement(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    pump_controller_step(&controller, &frame, 10u);
    frame.pressure_a_counts = 299u;
    pump_controller_step(&controller, &frame, 20u);
    assert(controller.outputs.fault == PUMP_FAULT_PRESSURE_RANGE);

    assert(pump_controller_init(&controller, &config, 30u));
    frame = healthy_frame(true);
    pump_controller_step(&controller, &frame, 40u);
    frame.pressure_b_counts = 2300u;
    pump_controller_step(&controller, &frame, 50u);
    assert(controller.outputs.fault == PUMP_FAULT_PRESSURE_DISAGREEMENT);
}

static void test_sensor_invalid_stale_and_watchdog_faults(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    pump_controller_step(&controller, &frame, 10u);
    frame.sensor_age_ms = 21u;
    pump_controller_step(&controller, &frame, 20u);
    assert(controller.outputs.fault == PUMP_FAULT_SENSOR_STALE);

    assert(pump_controller_init(&controller, &config, 30u));
    frame = healthy_frame(true);
    pump_controller_step(&controller, &frame, 40u);
    frame.valid_mask = (uint8_t)(PUMP_SENSOR_ALL & (uint8_t)~PUMP_SENSOR_PRESSURE_B);
    pump_controller_step(&controller, &frame, 50u);
    assert(controller.outputs.fault == PUMP_FAULT_INVALID_FRAME);

    assert(pump_controller_init(&controller, &config, 60u));
    frame = healthy_frame(true);
    pump_controller_step(&controller, &frame, 70u);
    pump_controller_step(&controller, &frame, 111u); /* 41 ms missed-task interval */
    assert(controller.outputs.fault == PUMP_FAULT_WATCHDOG);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);
    assert((uint32_t)(111u - 70u) <= 50u);
}

static void test_fault_reset_requires_stable_safe_inputs(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    pump_controller_step(&controller, &frame, 10u);
    frame.bubble_a = true;
    pump_controller_step(&controller, &frame, 20u);
    frame = healthy_frame(false);
    frame.reset_request = true;
    pump_controller_step(&controller, &frame, 30u);
    pump_controller_step(&controller, &frame, 529u);
    assert(controller.state == PUMP_STATE_SAFE_SHUTDOWN);
    pump_controller_step(&controller, &frame, 530u);
    assert(controller.state == PUMP_STATE_IDLE);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);
}

static void test_bad_configuration_starts_safe(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    config.pressure_min_counts = config.pressure_max_counts;
    assert(!pump_controller_init(&controller, &config, 0u));
    assert(controller.state == PUMP_STATE_SAFE_SHUTDOWN);
    assert(controller.outputs.fault == PUMP_FAULT_INVALID_CONFIGURATION);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);
}

int main(void)
{
    test_start_and_stop_interlocks();
    test_bubble_and_leak_force_safe_outputs();
    test_pressure_bounds_and_redundant_sensor_disagreement();
    test_sensor_invalid_stale_and_watchdog_faults();
    test_fault_reset_requires_stable_safe_inputs();
    test_bad_configuration_starts_safe();
    puts("PASS: 6 dialysis-pump controller test groups");
    return 0;
}
