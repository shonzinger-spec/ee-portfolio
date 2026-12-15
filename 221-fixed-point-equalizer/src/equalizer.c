#include "equalizer.h"

#include <limits.h>
#include <stddef.h>
#include <string.h>

#define Q15_ONE INT64_C(32768)
#define Q13_ONE INT64_C(8192)
#define Q15_HALF INT64_C(16384)
#define EQ_MAX_GAIN_HALF_DB 24
#define EQ_MIN_GAIN_HALF_DB (-24)
#define EQ_MIN_FREQUENCY_HZ 20U
#define EQ_MIN_Q_MILLI 500U
#define EQ_MAX_Q_MILLI 10000U

/* A = 10^(gain_db/40), stored as Q1.15.  The endpoints are -12 and +12 dB
 * in 0.5 dB steps.  Values were rounded offline; runtime paths are integer-only.
 */
static const int32_t gain_amplitude_q15[49] = {
    16423, 16902, 17396, 17904, 18427, 18965, 19519, 20089, 20675,
    21279, 21900, 22540, 23198, 23875, 24573, 25290, 26029, 26789,
    27571, 28376, 29205, 30057, 30935, 31838, 32768, 33725, 34710,
    35723, 36766, 37840, 38945, 40082, 41252, 42457, 43697, 44973,
    46286, 47638, 49029, 50460, 51934, 53450, 55011, 56617, 58271,
    59972, 61723, 63526, 65381
};

/* arctan(2^-i) in unsigned turns scaled by 2^32, and CORDIC gain compensation. */
static const int64_t cordic_atan_turn_q32[31] = {
    INT64_C(536870912), INT64_C(316933406), INT64_C(167458907),
    INT64_C(85004756), INT64_C(42667331), INT64_C(21354465),
    INT64_C(10679838), INT64_C(5340245), INT64_C(2670163),
    INT64_C(1335087), INT64_C(667544), INT64_C(333772), INT64_C(166886),
    INT64_C(83443), INT64_C(41722), INT64_C(20861), INT64_C(10430),
    INT64_C(5215), INT64_C(2608), INT64_C(1304), INT64_C(652),
    INT64_C(326), INT64_C(163), INT64_C(81), INT64_C(41), INT64_C(20),
    INT64_C(10), INT64_C(5), INT64_C(3), INT64_C(1), INT64_C(1)
};
#define CORDIC_GAIN_Q30 INT64_C(652032874)

static int64_t divide_round_nearest(int64_t numerator, int64_t denominator)
{
    int64_t magnitude;

    if (denominator == 0) {
        return 0;
    }
    if (denominator < 0) {
        numerator = -numerator;
        denominator = -denominator;
    }
    magnitude = (numerator < 0) ? -numerator : numerator;
    magnitude = (magnitude + denominator / 2) / denominator;
    return (numerator < 0) ? -magnitude : magnitude;
}

static int32_t multiply_q15(int64_t left_q15, int64_t right_q15)
{
    return (int32_t)divide_round_nearest(left_q15 * right_q15, Q15_ONE);
}

static int32_t saturate_q15(int64_t value, uint32_t *count)
{
    if (value > INT16_MAX) {
        if (count != NULL) {
            ++(*count);
        }
        return INT16_MAX;
    }
    if (value < INT16_MIN) {
        if (count != NULL) {
            ++(*count);
        }
        return INT16_MIN;
    }
    return (int32_t)value;
}

static int64_t arithmetic_shift_right(int64_t value, int32_t shift)
{
    int64_t divisor = INT64_C(1) << shift;
    if (value >= 0) {
        return value / divisor;
    }
    return -(((-value) + divisor - 1) / divisor);
}

static int64_t integer_sqrt_u64(uint64_t value)
{
    uint64_t result = 0U;
    uint64_t bit = UINT64_C(1) << 62;

    while (bit > value) {
        bit >>= 2;
    }
    while (bit != 0U) {
        if (value >= result + bit) {
            value -= result + bit;
            result = (result >> 1) + bit;
        } else {
            result >>= 1;
        }
        bit >>= 2;
    }
    return (int64_t)result;
}

static bool to_q13(int64_t value, int16_t *destination)
{
    if (value < INT16_MIN || value > INT16_MAX) {
        return false;
    }
    *destination = (int16_t)value;
    return true;
}

void eq_sincos_turn_q15(uint32_t phase_turn_q32, int16_t *cosine_q15, int16_t *sine_q15)
{
    uint32_t quadrant;
    uint32_t offset;
    int64_t angle_turn_q32;
    int64_t x_q30 = CORDIC_GAIN_Q30;
    int64_t y_q30 = 0;
    int64_t z_turn_q32;
    int32_t cos_sign;
    int32_t sin_sign;
    int32_t index;

    if (cosine_q15 == NULL || sine_q15 == NULL) {
        return;
    }
    quadrant = phase_turn_q32 >> 30;
    offset = phase_turn_q32 & UINT32_C(0x3fffffff);
    if (quadrant == 0U || quadrant == 2U) {
        angle_turn_q32 = (int64_t)offset;
    } else {
        angle_turn_q32 = INT64_C(1073741824) - (int64_t)offset;
    }
    cos_sign = (quadrant == 1U || quadrant == 2U) ? -1 : 1;
    sin_sign = (quadrant >= 2U) ? -1 : 1;
    z_turn_q32 = angle_turn_q32;

    for (index = 0; index < 31; ++index) {
        int64_t old_x = x_q30;
        int64_t old_y = y_q30;
        if (z_turn_q32 >= 0) {
            x_q30 = old_x - arithmetic_shift_right(old_y, index);
            y_q30 = old_y + arithmetic_shift_right(old_x, index);
            z_turn_q32 -= cordic_atan_turn_q32[index];
        } else {
            x_q30 = old_x + arithmetic_shift_right(old_y, index);
            y_q30 = old_y - arithmetic_shift_right(old_x, index);
            z_turn_q32 += cordic_atan_turn_q32[index];
        }
    }
    x_q30 *= cos_sign;
    y_q30 *= sin_sign;
    *cosine_q15 = (int16_t)saturate_q15(divide_round_nearest(x_q30, INT64_C(32768)), NULL);
    *sine_q15 = (int16_t)saturate_q15(divide_round_nearest(y_q30, INT64_C(32768)), NULL);
}

static bool validate_config(const eq_band_config_t *config)
{
    if (config == NULL || config->sample_rate_hz < 1000U ||
        config->frequency_hz < EQ_MIN_FREQUENCY_HZ ||
        config->frequency_hz < config->sample_rate_hz / 96U ||
        config->frequency_hz >= config->sample_rate_hz / 2U ||
        config->q_milli < EQ_MIN_Q_MILLI || config->q_milli > EQ_MAX_Q_MILLI ||
        config->gain_half_db < EQ_MIN_GAIN_HALF_DB ||
        config->gain_half_db > EQ_MAX_GAIN_HALF_DB) {
        return false;
    }
    return true;
}

static bool stable_q13(int16_t a1_q13, int16_t a2_q13)
{
    int32_t a1 = a1_q13;
    int32_t a2 = a2_q13;
    return (Q13_ONE + a1 + a2 > 0) &&
           (Q13_ONE - a1 + a2 > 0) &&
           (Q13_ONE - a2 > 0);
}

static int64_t coefficient_divide_q15(int64_t numerator_q15, int64_t a0_q15)
{
    return divide_round_nearest(numerator_q15 * Q13_ONE, a0_q15);
}

bool eq_design_biquad(eq_filter_kind_t kind, const eq_band_config_t *config,
                      eq_coefficients_t *coefficients)
{
    eq_coefficients_t designed_coefficients;
    uint64_t phase_product;
    uint32_t phase_turn_q32;
    int16_t cosine_q15;
    int16_t sine_q15;
    int64_t amplitude_q15;
    int64_t inverse_amplitude_q15;
    int64_t alpha_q15;
    int64_t beta_q15;
    int64_t one_plus_a;
    int64_t one_minus_a;
    int64_t cosine_times;
    int64_t a0_q15;
    int64_t b0_q15;
    int64_t b1_q15;
    int64_t b2_q15;
    int64_t a1_q15;
    int64_t a2_q15;
    int64_t q13_b0;
    int64_t q13_b1;
    int64_t q13_b2;
    int64_t q13_a1;
    int64_t q13_a2;
    int64_t square_root_amplitude_q15;
    int32_t gain_index;

    if (coefficients == NULL || !validate_config(config) ||
        (kind != EQ_FILTER_LOW_SHELF && kind != EQ_FILTER_PEAKING &&
         kind != EQ_FILTER_HIGH_SHELF)) {
        return false;
    }
    phase_product = ((uint64_t)config->frequency_hz << 32);
    phase_turn_q32 = (uint32_t)(phase_product / config->sample_rate_hz);
    eq_sincos_turn_q15(phase_turn_q32, &cosine_q15, &sine_q15);

    gain_index = (int32_t)config->gain_half_db - EQ_MIN_GAIN_HALF_DB;
    amplitude_q15 = gain_amplitude_q15[gain_index];
    inverse_amplitude_q15 = divide_round_nearest(Q15_ONE * Q15_ONE, amplitude_q15);
    one_plus_a = amplitude_q15 + Q15_ONE;
    one_minus_a = amplitude_q15 - Q15_ONE;

    if (kind == EQ_FILTER_PEAKING) {
        alpha_q15 = divide_round_nearest((int64_t)sine_q15 * 1000,
                                         (int64_t)2 * config->q_milli);
        a0_q15 = Q15_ONE + multiply_q15(alpha_q15, inverse_amplitude_q15);
        b0_q15 = Q15_ONE + multiply_q15(alpha_q15, amplitude_q15);
        b1_q15 = -(int64_t)2 * cosine_q15;
        b2_q15 = Q15_ONE - multiply_q15(alpha_q15, amplitude_q15);
        a1_q15 = b1_q15;
        a2_q15 = Q15_ONE - multiply_q15(alpha_q15, inverse_amplitude_q15);
        q13_b0 = coefficient_divide_q15(b0_q15, a0_q15);
        q13_b1 = coefficient_divide_q15(b1_q15, a0_q15);
        q13_b2 = coefficient_divide_q15(b2_q15, a0_q15);
        q13_a1 = coefficient_divide_q15(a1_q15, a0_q15);
        q13_a2 = coefficient_divide_q15(a2_q15, a0_q15);
    } else {
        square_root_amplitude_q15 = integer_sqrt_u64((uint64_t)amplitude_q15 * Q15_ONE);
        /* Shelf slope S=1 gives beta = sqrt(2*A) * sin(omega). */
        beta_q15 = multiply_q15(multiply_q15(square_root_amplitude_q15, sine_q15), 46341);
        cosine_times = multiply_q15(one_minus_a, cosine_q15);
        if (kind == EQ_FILTER_LOW_SHELF) {
            a0_q15 = one_plus_a + cosine_times + beta_q15;
            b0_q15 = multiply_q15(amplitude_q15,
                                   one_plus_a - cosine_times + beta_q15);
            b1_q15 = 2 * multiply_q15(amplitude_q15,
                                      one_minus_a - multiply_q15(one_plus_a, cosine_q15));
            b2_q15 = multiply_q15(amplitude_q15,
                                   one_plus_a - cosine_times - beta_q15);
            a1_q15 = -2 * (one_minus_a + multiply_q15(one_plus_a, cosine_q15));
            a2_q15 = one_plus_a + cosine_times - beta_q15;
        } else {
            a0_q15 = one_plus_a - cosine_times + beta_q15;
            b0_q15 = multiply_q15(amplitude_q15,
                                   one_plus_a + cosine_times + beta_q15);
            b1_q15 = -2 * multiply_q15(amplitude_q15,
                                       one_minus_a + multiply_q15(one_plus_a, cosine_q15));
            b2_q15 = multiply_q15(amplitude_q15,
                                   one_plus_a + cosine_times - beta_q15);
            a1_q15 = 2 * (one_minus_a - multiply_q15(one_plus_a, cosine_q15));
            a2_q15 = one_plus_a - cosine_times - beta_q15;
        }
        q13_b0 = coefficient_divide_q15(b0_q15, a0_q15);
        q13_b1 = coefficient_divide_q15(b1_q15, a0_q15);
        q13_b2 = coefficient_divide_q15(b2_q15, a0_q15);
        q13_a1 = coefficient_divide_q15(a1_q15, a0_q15);
        q13_a2 = coefficient_divide_q15(a2_q15, a0_q15);
    }

    if (!to_q13(q13_b0, &designed_coefficients.b0_q13) ||
        !to_q13(q13_b1, &designed_coefficients.b1_q13) ||
        !to_q13(q13_b2, &designed_coefficients.b2_q13) ||
        !to_q13(q13_a1, &designed_coefficients.a1_q13) ||
        !to_q13(q13_a2, &designed_coefficients.a2_q13) ||
        !stable_q13(designed_coefficients.a1_q13, designed_coefficients.a2_q13)) {
        return false;
    }
    *coefficients = designed_coefficients;
    return true;
}

static void initialize_section(eq_biquad_t *section, const eq_coefficients_t *coefficients)
{
    memset(section, 0, sizeof(*section));
    section->coefficients = *coefficients;
}

bool eq_init(equalizer_t *equalizer, uint32_t sample_rate_hz,
             const eq_band_config_t *bass, const eq_band_config_t *mid,
             const eq_band_config_t *treble)
{
    eq_coefficients_t bass_coefficients;
    eq_coefficients_t mid_coefficients;
    eq_coefficients_t treble_coefficients;

    if (equalizer == NULL || bass == NULL || mid == NULL || treble == NULL ||
        bass->sample_rate_hz != sample_rate_hz ||
        mid->sample_rate_hz != sample_rate_hz ||
        treble->sample_rate_hz != sample_rate_hz ||
        !eq_design_biquad(EQ_FILTER_LOW_SHELF, bass, &bass_coefficients) ||
        !eq_design_biquad(EQ_FILTER_PEAKING, mid, &mid_coefficients) ||
        !eq_design_biquad(EQ_FILTER_HIGH_SHELF, treble, &treble_coefficients)) {
        return false;
    }
    memset(equalizer, 0, sizeof(*equalizer));
    initialize_section(&equalizer->bass, &bass_coefficients);
    initialize_section(&equalizer->mid, &mid_coefficients);
    initialize_section(&equalizer->treble, &treble_coefficients);
    return true;
}

void eq_reset(equalizer_t *equalizer)
{
    if (equalizer != NULL) {
        equalizer->bass.x1_q15 = 0;
        equalizer->bass.x2_q15 = 0;
        equalizer->bass.y1_q15 = 0;
        equalizer->bass.y2_q15 = 0;
        equalizer->bass.saturation_count = 0U;
        equalizer->mid.x1_q15 = 0;
        equalizer->mid.x2_q15 = 0;
        equalizer->mid.y1_q15 = 0;
        equalizer->mid.y2_q15 = 0;
        equalizer->mid.saturation_count = 0U;
        equalizer->treble.x1_q15 = 0;
        equalizer->treble.x2_q15 = 0;
        equalizer->treble.y1_q15 = 0;
        equalizer->treble.y2_q15 = 0;
        equalizer->treble.saturation_count = 0U;
        equalizer->total_saturation_count = 0U;
    }
}

static int16_t process_section(eq_biquad_t *section, int16_t input_q15)
{
    const eq_coefficients_t *coefficients = &section->coefficients;
    int64_t accumulator_q28;
    int64_t rounded_q15;
    int32_t output_q15;

    accumulator_q28 = (int64_t)coefficients->b0_q13 * input_q15 +
                      (int64_t)coefficients->b1_q13 * section->x1_q15 +
                      (int64_t)coefficients->b2_q13 * section->x2_q15 -
                      (int64_t)coefficients->a1_q13 * section->y1_q15 -
                      (int64_t)coefficients->a2_q13 * section->y2_q15;
    /* Symmetric round-to-nearest before Q3.13 × Q1.15 -> Q1.15 conversion. */
    rounded_q15 = divide_round_nearest(accumulator_q28, Q13_ONE);
    output_q15 = saturate_q15(rounded_q15, &section->saturation_count);
    section->x2_q15 = section->x1_q15;
    section->x1_q15 = input_q15;
    section->y2_q15 = section->y1_q15;
    section->y1_q15 = output_q15;
    return (int16_t)output_q15;
}

int16_t eq_process_sample(equalizer_t *equalizer, int16_t input_q15)
{
    int16_t bass_output;
    int16_t mid_output;
    int16_t treble_output;

    if (equalizer == NULL) {
        return 0;
    }
    bass_output = process_section(&equalizer->bass, input_q15);
    mid_output = process_section(&equalizer->mid, bass_output);
    treble_output = process_section(&equalizer->treble, mid_output);
    equalizer->total_saturation_count = equalizer->bass.saturation_count +
                                        equalizer->mid.saturation_count +
                                        equalizer->treble.saturation_count;
    return treble_output;
}
