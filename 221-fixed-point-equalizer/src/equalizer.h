#ifndef FIXED_POINT_EQUALIZER_H
#define FIXED_POINT_EQUALIZER_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    EQ_FILTER_LOW_SHELF = 0,
    EQ_FILTER_PEAKING = 1,
    EQ_FILTER_HIGH_SHELF = 2
} eq_filter_kind_t;

typedef struct {
    int16_t b0_q13;
    int16_t b1_q13;
    int16_t b2_q13;
    int16_t a1_q13;
    int16_t a2_q13;
} eq_coefficients_t;

typedef struct {
    eq_coefficients_t coefficients;
    int32_t x1_q15;
    int32_t x2_q15;
    int32_t y1_q15;
    int32_t y2_q15;
    uint32_t saturation_count;
} eq_biquad_t;

typedef struct {
    uint32_t sample_rate_hz;
    uint32_t frequency_hz;
    uint16_t q_milli;
    int8_t gain_half_db;
} eq_band_config_t;

typedef struct {
    eq_biquad_t bass;
    eq_biquad_t mid;
    eq_biquad_t treble;
    uint32_t total_saturation_count;
} equalizer_t;

/* phase is an unsigned fraction of one turn; outputs are signed Q1.15. */
void eq_sincos_turn_q15(uint32_t phase_turn_q32, int16_t *cosine_q15, int16_t *sine_q15);

/* Derive and quantize a normalized RBJ-style section; no floating point is used. */
bool eq_design_biquad(eq_filter_kind_t kind, const eq_band_config_t *config,
                      eq_coefficients_t *coefficients);

bool eq_init(equalizer_t *equalizer, uint32_t sample_rate_hz,
             const eq_band_config_t *bass, const eq_band_config_t *mid,
             const eq_band_config_t *treble);

void eq_reset(equalizer_t *equalizer);
int16_t eq_process_sample(equalizer_t *equalizer, int16_t input_q15);

#endif
