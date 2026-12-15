#include "rps_2oo4.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const rps_config_t valid_config = {
    800u, 200u, 100u, 100u, 10u
};

static void set_input(rps_input_t *input, uint16_t pressure, uint16_t flow)
{
    size_t i;
    (void)memset(input, 0, sizeof(*input));
    input->valid_mask = 0x0fu;
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        input->pressure_raw[i] = pressure;
        input->flow_raw[i] = flow;
        input->last_update_ms[i] = 100u;
    }
}

static void test_normal_conditions_do_not_trip(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    assert(state.pressure_votes == 0u);
    assert(state.flow_votes == 0u);
}

static void test_one_isolated_high_pressure_channel_does_not_trip(void)
{
    rps_input_t input;
    rps_state_t state;
    size_t i;
    set_input(&input, 500u, 500u);
    input.pressure_raw[0] = 1000u;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    assert(state.pressure_votes == 0u);
    assert(state.pressure_fault_mask == 0x01u);
    for (i = 1u; i < RPS_CHANNEL_COUNT; ++i) {
        assert((state.pressure_fault_mask & (uint8_t)(1u << i)) == 0u);
    }
}

static void test_two_pressure_votes_scram_even_with_two_two_split(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.pressure_raw[0] = 900u;
    input.pressure_raw[1] = 910u;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    assert(state.pressure_votes == 2u);
    assert(state.scram_latched_at_ms == 100u);
    assert((state.trip_reason_mask & RPS_REASON_PRESSURE_VOTE) != 0u);
}

static void test_two_low_flow_votes_scram(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.flow_raw[0] = 100u;
    input.flow_raw[1] = 110u;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    assert(state.flow_votes == 2u);
    assert((state.trip_reason_mask & RPS_REASON_FLOW_VOTE) != 0u);
}

static void test_stale_channels_are_excluded(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.pressure_raw[0] = 900u;
    input.last_update_ms[0] = 80u;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    assert(state.pressure_votes == 0u);
    assert(state.pressure_fault_mask == 0x01u);
}

static void test_fewer_than_two_usable_channels_fails_safe(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.valid_mask = 0x01u;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    assert((state.trip_reason_mask & RPS_REASON_PRESSURE_DEGRADED) != 0u);
    assert((state.trip_reason_mask & RPS_REASON_FLOW_DEGRADED) != 0u);
}

static void test_scram_latches_until_safe_manual_reset(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 900u, 500u);
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    set_input(&input, 500u, 500u);
    assert(rps_evaluate(&valid_config, &input, 101u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    input.manual_reset_request = true;
    assert(rps_evaluate(&valid_config, &input, 102u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    assert(state.trip_reason_mask == 0u);
}

static void test_reset_is_ignored_while_trip_condition_remains(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 900u, 500u);
    input.manual_reset_request = true;
    rps_initialize(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    assert(state.pressure_votes == 4u);
}

static void test_invalid_configuration_fails_safe(void)
{
    rps_config_t invalid_config = valid_config;
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    invalid_config.max_sample_age_ms = 0u;
    rps_initialize(&state);
    assert(rps_evaluate(&invalid_config, &input, 123u, &state) == RPS_STATUS_BAD_ARGUMENT);
    assert(state.scram_latched);
    assert(state.scram_latched_at_ms == 123u);
    assert((state.trip_reason_mask & RPS_REASON_CONFIG_OR_INPUT) != 0u);
}

static void test_nominal_one_millisecond_polling_catches_trip(void)
{
    rps_input_t input;
    rps_state_t state;
    uint32_t detected_at = 0u;
    uint32_t poll_ms;
    bool detected = false;
    set_input(&input, 900u, 500u);
    rps_initialize(&state);
    for (poll_ms = 100u; poll_ms <= 115u; ++poll_ms) {
        if (rps_evaluate(&valid_config, &input, poll_ms, &state) != RPS_STATUS_OK) {
            assert(false);
        }
        if (state.scram_latched) {
            detected = true;
            detected_at = poll_ms - 100u;
            break;
        }
    }
    assert(detected);
    assert(detected_at <= 1u);
}

int main(void)
{
    test_normal_conditions_do_not_trip();
    test_one_isolated_high_pressure_channel_does_not_trip();
    test_two_pressure_votes_scram_even_with_two_two_split();
    test_two_low_flow_votes_scram();
    test_stale_channels_are_excluded();
    test_fewer_than_two_usable_channels_fails_safe();
    test_scram_latches_until_safe_manual_reset();
    test_reset_is_ignored_while_trip_condition_remains();
    test_invalid_configuration_fails_safe();
    test_nominal_one_millisecond_polling_catches_trip();
    puts("10 RPS 2oo4 tests passed");
    return 0;
}
