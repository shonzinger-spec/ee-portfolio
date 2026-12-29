#ifndef RPS_2OO4_H
#define RPS_2OO4_H

#include <stdbool.h>
#include <stdint.h>

#define RPS_CHANNEL_COUNT 4u

#define RPS_REASON_PRESSURE_VOTE      (1u << 0)
#define RPS_REASON_FLOW_VOTE          (1u << 1)
#define RPS_REASON_PRESSURE_DEGRADED  (1u << 2)
#define RPS_REASON_FLOW_DEGRADED      (1u << 3)
#define RPS_REASON_PRESSURE_CHANNEL_FAULT (1u << 4)
#define RPS_REASON_FLOW_CHANNEL_FAULT     (1u << 5)
#define RPS_REASON_CONFIG_OR_INPUT    (1u << 6)
#define RPS_REASON_STARTUP            (1u << 7)

typedef struct {
    uint16_t pressure_raw[RPS_CHANNEL_COUNT];
    uint16_t flow_raw[RPS_CHANNEL_COUNT];
    uint32_t last_update_ms[RPS_CHANNEL_COUNT];
    uint8_t valid_mask;
    bool manual_reset_request;
} rps_input_t;

typedef struct {
    uint16_t pressure_high_trip_raw;
    uint16_t flow_low_trip_raw;
    uint16_t pressure_max_spread_raw;
    uint16_t flow_max_spread_raw;
    uint32_t max_sample_age_ms;
} rps_config_t;

typedef struct {
    bool scram_latched;
    uint8_t pressure_votes;
    uint8_t flow_votes;
    uint8_t pressure_fault_mask;
    uint8_t flow_fault_mask;
    uint8_t trip_reason_mask;
    uint32_t scram_latched_at_ms;
    bool reset_request_seen; /* previous reset input; a reset needs a new press */
} rps_state_t;

typedef enum {
    RPS_STATUS_OK = 0,
    RPS_STATUS_BAD_ARGUMENT = 1
} rps_status_t;

bool rps_config_is_valid(const rps_config_t *config);
/* Start in the tripped state. Safe readings and a manual reset are needed to run. */
void rps_initialize(rps_state_t *state);
rps_status_t rps_evaluate(
    const rps_config_t *config,
    const rps_input_t *input,
    uint32_t now_ms,
    rps_state_t *state);

#endif
