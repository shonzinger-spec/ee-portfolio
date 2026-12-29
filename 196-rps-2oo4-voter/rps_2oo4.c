#include "rps_2oo4.h"

#include <stddef.h>
#include <string.h>

static uint8_t channel_bit(size_t index)
{
    return (uint8_t)(1u << index);
}

static uint8_t count_channels(uint8_t mask)
{
    uint8_t count = 0u;
    size_t i;
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        if ((mask & channel_bit(i)) != 0u) {
            ++count;
        }
    }
    return count;
}

bool rps_config_is_valid(const rps_config_t *config)
{
    if (config == NULL) {
        return false;
    }
    return (config->pressure_high_trip_raw > 0u)
        && (config->flow_low_trip_raw > 0u)
        && (config->pressure_max_spread_raw > 0u)
        && (config->flow_max_spread_raw > 0u)
        && (config->max_sample_age_ms > 0u);
}

void rps_initialize(rps_state_t *state)
{
    if (state != NULL) {
        (void)memset(state, 0, sizeof(*state));
        state->scram_latched = true;
        state->trip_reason_mask = RPS_REASON_STARTUP;
        state->reset_request_seen = true;
    }
}

/* Return the channels allowed to vote: every valid, fresh one. Peer agreement only
 * raises a fault flag and decides whether the group is degraded. It must not remove
 * votes, or two real alarms that differ widely would cancel each other. */
static uint8_t filter_channels(
    const uint16_t samples[RPS_CHANNEL_COUNT],
    const uint32_t update_ms[RPS_CHANNEL_COUNT],
    uint8_t valid_mask,
    uint32_t now_ms,
    uint32_t max_age_ms,
    uint16_t max_spread_raw,
    uint8_t *fault_mask,
    uint8_t *plausible_mask)
{
    uint8_t fresh_mask = 0u;
    uint8_t healthy_mask = 0u;
    uint8_t local_faults = 0u;
    size_t i;

    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        const uint8_t bit = channel_bit(i);
        const uint32_t age_ms = now_ms - update_ms[i];
        if (((valid_mask & bit) != 0u) && (age_ms <= max_age_ms)) {
            fresh_mask = (uint8_t)(fresh_mask | bit);
        } else {
            local_faults = (uint8_t)(local_faults | bit);
        }
    }

    /* A channel is plausible when it agrees with at least one fresh peer. */
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        const uint8_t bit = channel_bit(i);
        size_t j;
        bool has_peer = false;
        if ((fresh_mask & bit) == 0u) {
            continue;
        }
        for (j = 0u; j < RPS_CHANNEL_COUNT; ++j) {
            const uint8_t peer_bit = channel_bit(j);
            if ((i != j) && ((fresh_mask & peer_bit) != 0u)) {
                const uint32_t sample = (uint32_t)samples[i];
                const uint32_t peer = (uint32_t)samples[j];
                const uint32_t difference = (sample >= peer)
                    ? (sample - peer) : (peer - sample);
                if (difference <= (uint32_t)max_spread_raw) {
                    has_peer = true;
                    break;
                }
            }
        }
        if (has_peer) {
            healthy_mask = (uint8_t)(healthy_mask | bit);
        } else {
            local_faults = (uint8_t)(local_faults | bit);
        }
    }
    *fault_mask = local_faults;
    *plausible_mask = healthy_mask;
    return fresh_mask;
}

static uint8_t count_votes(
    const uint16_t samples[RPS_CHANNEL_COUNT],
    uint8_t voting_mask,
    uint16_t threshold,
    bool trip_when_high)
{
    size_t i;
    uint8_t votes = 0u;
    for (i = 0u; i < RPS_CHANNEL_COUNT; ++i) {
        const uint8_t bit = channel_bit(i);
        if ((voting_mask & bit) != 0u) {
            const bool vote = trip_when_high
                ? (samples[i] >= threshold)
                : (samples[i] <= threshold);
            if (vote) {
                ++votes;
            }
        }
    }
    return votes;
}

rps_status_t rps_evaluate(
    const rps_config_t *config,
    const rps_input_t *input,
    uint32_t now_ms,
    rps_state_t *state)
{
    uint8_t pressure_healthy;
    uint8_t flow_healthy;
    uint8_t pressure_voting;
    uint8_t flow_voting;
    uint8_t reason = 0u;
    uint8_t pressure_count;
    uint8_t flow_count;
    bool trip_condition = false;
    bool reset_pressed;

    if (state == NULL) {
        return RPS_STATUS_BAD_ARGUMENT;
    }
    if (!rps_config_is_valid(config) || (input == NULL)) {
        if (!state->scram_latched) {
            state->scram_latched_at_ms = now_ms;
        }
        state->scram_latched = true;
        state->trip_reason_mask = (uint8_t)(state->trip_reason_mask | RPS_REASON_CONFIG_OR_INPUT);
        state->reset_request_seen = true;
        return RPS_STATUS_BAD_ARGUMENT;
    }

    /* Act on a new press only, so a stuck or held reset cannot clear a later trip. */
    reset_pressed = input->manual_reset_request && !state->reset_request_seen;
    state->reset_request_seen = input->manual_reset_request;

    pressure_voting = filter_channels(
        input->pressure_raw,
        input->last_update_ms,
        input->valid_mask,
        now_ms,
        config->max_sample_age_ms,
        config->pressure_max_spread_raw,
        &state->pressure_fault_mask,
        &pressure_healthy);
    flow_voting = filter_channels(
        input->flow_raw,
        input->last_update_ms,
        input->valid_mask,
        now_ms,
        config->max_sample_age_ms,
        config->flow_max_spread_raw,
        &state->flow_fault_mask,
        &flow_healthy);
    pressure_count = count_votes(
        input->pressure_raw, pressure_voting, config->pressure_high_trip_raw, true);
    flow_count = count_votes(
        input->flow_raw, flow_voting, config->flow_low_trip_raw, false);
    state->pressure_votes = pressure_count;
    state->flow_votes = flow_count;

    if (pressure_count >= 2u) {
        reason = (uint8_t)(reason | RPS_REASON_PRESSURE_VOTE);
        trip_condition = true;
    }
    if (flow_count >= 2u) {
        reason = (uint8_t)(reason | RPS_REASON_FLOW_VOTE);
        trip_condition = true;
    }
    if (state->pressure_fault_mask != 0u) {
        reason = (uint8_t)(reason | RPS_REASON_PRESSURE_CHANNEL_FAULT);
    }
    if (state->flow_fault_mask != 0u) {
        reason = (uint8_t)(reason | RPS_REASON_FLOW_CHANNEL_FAULT);
    }
    if (count_channels(pressure_healthy) < 2u) {
        reason = (uint8_t)(reason | RPS_REASON_PRESSURE_DEGRADED);
        trip_condition = true;
    }
    if (count_channels(flow_healthy) < 2u) {
        reason = (uint8_t)(reason | RPS_REASON_FLOW_DEGRADED);
        trip_condition = true;
    }

    if (reset_pressed && (reason == 0u) && !trip_condition) {
        state->scram_latched = false;
        state->trip_reason_mask = 0u;
        state->scram_latched_at_ms = 0u;
    } else if (trip_condition) {
        if (!state->scram_latched) {
            state->scram_latched_at_ms = now_ms;
        }
        state->scram_latched = true;
        state->trip_reason_mask = (uint8_t)(state->trip_reason_mask | reason);
    } else if (!state->scram_latched) {
        state->trip_reason_mask = reason;
    }
    return RPS_STATUS_OK;
}
