#include "rps_2oo4.h"

#undef NDEBUG /* the checks below must always run */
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

/* Leave the start-up trip the way an operator would: safe readings, then a reset press. */
static void start_running(rps_state_t *state)
{
    rps_input_t input;
    set_input(&input, 500u, 500u);
    rps_initialize(state);
    assert(rps_evaluate(&valid_config, &input, 100u, state) == RPS_STATUS_OK);
    input.manual_reset_request = true;
    assert(rps_evaluate(&valid_config, &input, 100u, state) == RPS_STATUS_OK);
    assert(!state->scram_latched);
    input.manual_reset_request = false;
    assert(rps_evaluate(&valid_config, &input, 100u, state) == RPS_STATUS_OK);
}

static void test_normal_conditions_do_not_trip(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    start_running(&state);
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
    start_running(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    assert(state.pressure_votes == 1u);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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
    start_running(&state);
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

static uint8_t count_over(const uint16_t values[RPS_CHANNEL_COUNT], bool high)
{
    uint8_t n = 0u;
    size_t i;
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        n = (uint8_t)(n + ((high ? values[i] >= 800u : values[i] <= 200u) ? 1u : 0u));
    }
    return n;
}

/* Every combination of these levels, including two alarms that disagree with each other. */
static void test_any_two_alarms_scram_and_one_does_not(void)
{
    static const uint16_t pressure[] = {500u, 550u, 799u, 800u, 850u, 1000u, 65535u};
    static const uint16_t flow[] = {0u, 90u, 200u, 201u, 500u, 550u, 65535u};
    size_t n;
    int high;
    for (high = 0; high < 2; ++high) {
        for (n = 0u; n < 7u * 7u * 7u * 7u; ++n) {
            rps_input_t input;
            rps_state_t state;
            size_t i, rest = n;
            uint8_t votes;
            set_input(&input, 500u, 500u);
            for (i = 0u; i < RPS_CHANNEL_COUNT; ++i, rest /= 7u) {
                if (high != 0) { input.pressure_raw[i] = pressure[rest % 7u]; }
                else { input.flow_raw[i] = flow[rest % 7u]; }
            }
            votes = count_over((high != 0) ? input.pressure_raw : input.flow_raw, high != 0);
            start_running(&state);
            assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
            assert(((high != 0) ? state.pressure_votes : state.flow_votes) == votes);
            if (votes >= 2u) {
                assert(state.scram_latched);
            } else if ((state.trip_reason_mask
                        & (RPS_REASON_PRESSURE_DEGRADED | RPS_REASON_FLOW_DEGRADED)) == 0u) {
                assert(!state.scram_latched);
            }
        }
    }
}

static void test_spread_and_age_limits(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.pressure_raw[0] = 600u;
    start_running(&state);
    assert(rps_evaluate(&valid_config, &input, 110u, &state) == RPS_STATUS_OK);
    assert(state.pressure_fault_mask == 0u); /* spread 100 and age 10 are both allowed */
    input.pressure_raw[0] = 601u;
    assert(rps_evaluate(&valid_config, &input, 110u, &state) == RPS_STATUS_OK);
    assert(state.pressure_fault_mask == 0x01u);
    input.pressure_raw[0] = 500u;
    input.last_update_ms[2] = 99u;
    assert(rps_evaluate(&valid_config, &input, 110u, &state) == RPS_STATUS_OK);
    assert(state.pressure_fault_mask == 0x04u && state.flow_fault_mask == 0x04u);
    assert(!state.scram_latched);
}

static void test_stale_and_invalid_channels_cannot_vote(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.pressure_raw[0] = 900u;
    input.pressure_raw[1] = 900u;
    input.last_update_ms[0] = 80u;
    start_running(&state);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.pressure_votes == 1u && !state.scram_latched);
    input.last_update_ms[0] = 100u;
    input.valid_mask = 0x0eu;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.pressure_votes == 1u && !state.scram_latched);
}

static void test_clock_rollover_and_future_timestamps(void)
{
    rps_input_t input;
    rps_state_t state;
    size_t i;
    set_input(&input, 500u, 500u);
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) { input.last_update_ms[i] = UINT32_MAX - 1u; }
    start_running(&state);
    assert(rps_evaluate(&valid_config, &input, 3u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched && state.pressure_fault_mask == 0u);
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) { input.last_update_ms[i] = 5u; }
    assert(rps_evaluate(&valid_config, &input, 4u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched); /* a sample from the future is treated as stale */
}

static void test_starts_tripped_and_needs_a_new_reset_press(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    input.manual_reset_request = true; /* stuck before power-up */
    rps_initialize(&state);
    assert(state.scram_latched && state.trip_reason_mask == RPS_REASON_STARTUP);
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
    input.manual_reset_request = false;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    input.manual_reset_request = true;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(!state.scram_latched);
    /* Still held through a trip: normal readings must not clear it. */
    input.pressure_raw[0] = 900u;
    input.pressure_raw[1] = 900u;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    set_input(&input, 500u, 500u);
    input.manual_reset_request = true;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
}

static void test_reset_is_refused_while_a_channel_is_faulty(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 500u, 500u);
    rps_initialize(&state);
    input.valid_mask = 0x07u;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    input.manual_reset_request = true;
    assert(rps_evaluate(&valid_config, &input, 100u, &state) == RPS_STATUS_OK);
    assert(state.scram_latched);
}

static void test_first_trip_time_is_kept(void)
{
    rps_input_t input;
    rps_state_t state;
    set_input(&input, 900u, 500u);
    start_running(&state);
    assert(rps_evaluate(&valid_config, &input, 101u, &state) == RPS_STATUS_OK);
    assert(rps_evaluate(NULL, &input, 109u, &state) == RPS_STATUS_BAD_ARGUMENT);
    assert(state.scram_latched_at_ms == 101u);
    assert((state.trip_reason_mask & RPS_REASON_CONFIG_OR_INPUT) != 0u);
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
    test_any_two_alarms_scram_and_one_does_not();
    test_spread_and_age_limits();
    test_stale_and_invalid_channels_cannot_vote();
    test_clock_rollover_and_future_timestamps();
    test_starts_tripped_and_needs_a_new_reset_press();
    test_reset_is_refused_while_a_channel_is_faulty();
    test_first_trip_time_is_kept();
    puts("17 RPS 2oo4 tests passed");
    return 0;
}
