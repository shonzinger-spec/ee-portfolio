#include "pump_controller.h"

#undef NDEBUG /* the checks below must always run */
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

/* Initialize at `now`, show an idle frame, then request a run 10 ms later. */
static void start_running(PumpController *controller, uint32_t now)
{
    PumpConfig config = safe_config();
    PumpSensorFrame idle = healthy_frame(false);
    PumpSensorFrame run = healthy_frame(true);
    assert(pump_controller_init(controller, &config, now));
    pump_controller_step(controller, &idle, now);
    pump_controller_step(controller, &run, now + 10u);
    assert(controller->state == PUMP_STATE_RUN);
    assert(controller->outputs.motor_enable && !controller->outputs.clamp_closed);
}

static void assert_tripped(const PumpController *controller, PumpFault fault)
{
    assert(controller->state == PUMP_STATE_SAFE_SHUTDOWN);
    assert(controller->outputs.fault == fault);
    assert(!controller->outputs.motor_enable && controller->outputs.clamp_closed);
    assert(controller->outputs.alarm_latched);
}

static void test_start_and_stop_interlocks(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame frame = healthy_frame(true);
    assert(pump_controller_init(&controller, &config, 0u));
    assert(!controller.outputs.motor_enable);
    assert(controller.outputs.clamp_closed);
    frame.run_request = false;
    pump_controller_step(&controller, &frame, 0u);
    frame.run_request = true;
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

/* One changed input per row, each applied to a running pump. */
static void test_every_unsafe_input_trips_in_the_same_step(void)
{
    size_t i;
    for (i = 0u; i < 16u; ++i) {
        PumpController controller;
        PumpSensorFrame frame = healthy_frame(true);
        PumpFault expected = PUMP_FAULT_NONE;
        start_running(&controller, 0u);
        switch (i) {
        case 0u: frame.bubble_a = true; expected = PUMP_FAULT_BUBBLE; break;
        case 1u: frame.bubble_b = true; expected = PUMP_FAULT_BUBBLE; break;
        case 2u: frame.leak_detected = true; expected = PUMP_FAULT_LEAK; break;
        case 3u: frame.watchdog_ok = false; expected = PUMP_FAULT_WATCHDOG; break;
        case 4u: frame.sensor_age_ms = 21u; expected = PUMP_FAULT_SENSOR_STALE; break;
        case 5u: frame.pressure_a_counts = 299u; frame.pressure_b_counts = 310u;
                 expected = PUMP_FAULT_PRESSURE_RANGE; break;
        case 6u: frame.pressure_a_counts = 310u; frame.pressure_b_counts = 299u;
                 expected = PUMP_FAULT_PRESSURE_RANGE; break;
        case 7u: frame.pressure_a_counts = 3701u; frame.pressure_b_counts = 3690u;
                 expected = PUMP_FAULT_PRESSURE_RANGE; break;
        case 8u: frame.pressure_a_counts = 3690u; frame.pressure_b_counts = 3701u;
                 expected = PUMP_FAULT_PRESSURE_RANGE; break;
        case 9u: frame.pressure_b_counts = 2201u; expected = PUMP_FAULT_PRESSURE_DISAGREEMENT; break;
        case 10u: frame.pressure_b_counts = 1399u; expected = PUMP_FAULT_PRESSURE_DISAGREEMENT; break;
        default:
            if (i == 15u) {
                frame.valid_mask = 0x9fu; /* all sensors plus an undefined bit */
            } else {
                const unsigned missing = 1u << (i - 11u);
                frame.valid_mask = (uint8_t)((unsigned)PUMP_SENSOR_ALL & ~missing);
            }
            expected = PUMP_FAULT_INVALID_FRAME;
            break;
        }
        pump_controller_step(&controller, &frame, 20u);
        assert_tripped(&controller, expected);
    }
    {
        PumpController controller;
        start_running(&controller, 0u);
        pump_controller_step(&controller, 0, 20u);
        assert_tripped(&controller, PUMP_FAULT_INVALID_FRAME);
        start_running(&controller, 0u);
        pump_controller_force_safe(&controller, PUMP_FAULT_LEAK);
        assert_tripped(&controller, PUMP_FAULT_LEAK);
    }
}

static void test_values_at_the_limits_are_accepted(void)
{
    PumpController controller;
    PumpSensorFrame frame = healthy_frame(true);
    start_running(&controller, 0u);
    frame.sensor_age_ms = 20u;
    frame.pressure_b_counts = 2200u;
    pump_controller_step(&controller, &frame, 40u); /* 30 ms since the last step */
    assert(controller.state == PUMP_STATE_RUN);
    frame.pressure_a_counts = 3700u;
    frame.pressure_b_counts = 3700u;
    pump_controller_step(&controller, &frame, 50u);
    assert(controller.state == PUMP_STATE_RUN);
}

static void test_missed_task_trips_across_tick_wrap(void)
{
    PumpController controller;
    PumpSensorFrame frame = healthy_frame(true);
    start_running(&controller, UINT32_MAX - 15u);
    pump_controller_step(&controller, &frame, 4u);
    assert(controller.state == PUMP_STATE_RUN);
    pump_controller_step(&controller, &frame, 35u);
    assert_tripped(&controller, PUMP_FAULT_WATCHDOG);
}

static void test_run_needs_a_new_request(void)
{
    PumpController controller;
    PumpConfig config = safe_config();
    PumpSensorFrame run = healthy_frame(true);
    PumpSensorFrame idle = healthy_frame(false);
    assert(pump_controller_init(&controller, &config, 0u));
    pump_controller_step(&controller, &run, 10u); /* already on at power-up */
    pump_controller_step(&controller, &run, 20u);
    assert(controller.state == PUMP_STATE_IDLE && !controller.outputs.motor_enable);
    pump_controller_step(&controller, &idle, 30u);
    pump_controller_step(&controller, &run, 5000u); /* appeared while nobody was watching */
    pump_controller_step(&controller, &run, 5010u);
    assert(controller.state == PUMP_STATE_IDLE);
    pump_controller_step(&controller, &idle, 5020u);
    pump_controller_step(&controller, &run, 5030u);
    assert(controller.state == PUMP_STATE_RUN);
}

/* Step every 10 ms from `from` to `to` inclusive. */
static void step_for(PumpController *controller, const PumpSensorFrame *frame,
                     uint32_t from, uint32_t to)
{
    uint32_t t;
    for (t = from; t <= to; t += 10u) { pump_controller_step(controller, frame, t); }
}

/* A bubble at 20 ms, then the reset released at 30 ms. */
static void trip_and_release(PumpController *controller)
{
    PumpSensorFrame frame = healthy_frame(true);
    start_running(controller, 0u);
    frame.bubble_a = true;
    pump_controller_step(controller, &frame, 20u);
    frame = healthy_frame(false);
    pump_controller_step(controller, &frame, 30u);
    assert_tripped(controller, PUMP_FAULT_BUBBLE);
}

static void test_fault_reset_requires_stable_safe_inputs(void)
{
    PumpController controller;
    PumpSensorFrame reset = healthy_frame(false);
    PumpSensorFrame other;
    reset.reset_request = true;

    trip_and_release(&controller);
    step_for(&controller, &reset, 40u, 530u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE); /* 490 ms is not enough */
    pump_controller_step(&controller, &reset, 540u);
    assert(controller.state == PUMP_STATE_IDLE && controller.outputs.fault == PUMP_FAULT_NONE);
    assert(!controller.outputs.motor_enable && controller.outputs.clamp_closed);

    /* Two healthy frames far apart are not 500 ms of healthy frames. */
    trip_and_release(&controller);
    pump_controller_step(&controller, &reset, 40u);
    pump_controller_step(&controller, &reset, 10040u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE);
    step_for(&controller, &reset, 10050u, 10530u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE);
    pump_controller_step(&controller, &reset, 10540u);
    assert(controller.state == PUMP_STATE_IDLE);

    /* One unsafe frame restarts the period. */
    trip_and_release(&controller);
    step_for(&controller, &reset, 40u, 500u);
    other = reset;
    other.leak_detected = true;
    pump_controller_step(&controller, &other, 510u);
    step_for(&controller, &reset, 520u, 1010u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE); /* the first fault is kept */

    /* No reset while a run is requested. */
    trip_and_release(&controller);
    other = reset;
    other.run_request = true;
    step_for(&controller, &other, 40u, 1000u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE);
}

static void test_reset_held_since_before_the_fault_does_nothing(void)
{
    PumpController controller;
    PumpSensorFrame frame = healthy_frame(true);
    start_running(&controller, 0u);
    frame.reset_request = true;
    pump_controller_step(&controller, &frame, 20u);
    frame.bubble_a = true;
    pump_controller_step(&controller, &frame, 30u);
    frame = healthy_frame(false);
    frame.reset_request = true;
    step_for(&controller, &frame, 40u, 2000u);
    assert_tripped(&controller, PUMP_FAULT_BUBBLE);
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
    test_every_unsafe_input_trips_in_the_same_step();
    test_values_at_the_limits_are_accepted();
    test_missed_task_trips_across_tick_wrap();
    test_run_needs_a_new_request();
    test_fault_reset_requires_stable_safe_inputs();
    test_reset_held_since_before_the_fault_does_nothing();
    test_bad_configuration_starts_safe();
    puts("PASS: 8 dialysis-pump controller test groups");
    return 0;
}
