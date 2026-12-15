#include "equalizer.h"

#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SAMPLE_RATE_HZ 48000U
#define TEST_SAMPLES 12000U
#define SETTLE_SAMPLES 4000U
#define TONE_AMPLITUDE_Q15 7000

static unsigned checks;
static unsigned failures;

static void check(bool condition, const char *name)
{
    ++checks;
    if (!condition) {
        ++failures;
        (void)fprintf(stderr, "FAIL: %s\n", name);
    }
}

static eq_band_config_t config(uint32_t frequency_hz, uint16_t q_milli, int8_t gain_half_db)
{
    eq_band_config_t result;
    result.sample_rate_hz = SAMPLE_RATE_HZ;
    result.frequency_hz = frequency_hz;
    result.q_milli = q_milli;
    result.gain_half_db = gain_half_db;
    return result;
}

static bool initialize(equalizer_t *equalizer, eq_band_config_t bass,
                       eq_band_config_t mid, eq_band_config_t treble)
{
    return eq_init(equalizer, SAMPLE_RATE_HZ, &bass, &mid, &treble);
}

static uint64_t tone_energy_ratio(uint32_t test_frequency_hz,
                                 eq_band_config_t bass,
                                 eq_band_config_t mid,
                                 eq_band_config_t treble)
{
    equalizer_t equalizer;
    uint32_t phase_increment_q32;
    uint32_t index;
    uint64_t input_energy = 0U;
    uint64_t output_energy = 0U;

    if (!initialize(&equalizer, bass, mid, treble)) {
        return 0U;
    }
    phase_increment_q32 = (uint32_t)(((uint64_t)test_frequency_hz << 32) / SAMPLE_RATE_HZ);
    for (index = 0U; index < TEST_SAMPLES; ++index) {
        int16_t cosine_q15;
        int16_t sine_q15;
        int16_t input_q15;
        int16_t output_q15;
        eq_sincos_turn_q15(phase_increment_q32 * index, &cosine_q15, &sine_q15);
        input_q15 = (int16_t)(((int32_t)TONE_AMPLITUDE_Q15 * sine_q15) / 32768);
        output_q15 = eq_process_sample(&equalizer, input_q15);
        if (index >= SETTLE_SAMPLES) {
            input_energy += (uint64_t)((int32_t)input_q15 * input_q15);
            output_energy += (uint64_t)((int32_t)output_q15 * output_q15);
        }
    }
    return (output_energy * 1000U) / input_energy;
}

static void test_cordic_cardinals(void)
{
    static const uint32_t phases[] = {
        UINT32_C(0), UINT32_C(0x40000000), UINT32_C(0x80000000), UINT32_C(0xc0000000)
    };
    static const int16_t expected_cosine[] = {32767, 0, -32768, 0};
    static const int16_t expected_sine[] = {0, 32767, 0, -32768};
    size_t index;

    for (index = 0U; index < 4U; ++index) {
        int16_t cosine_q15;
        int16_t sine_q15;
        eq_sincos_turn_q15(phases[index], &cosine_q15, &sine_q15);
        check(abs((int)cosine_q15 - expected_cosine[index]) <= 4,
              "CORDIC cosine cardinal within 4 LSB");
        check(abs((int)sine_q15 - expected_sine[index]) <= 4,
              "CORDIC sine cardinal within 4 LSB");
    }
}

static void test_coefficients_and_unity(void)
{
    eq_band_config_t bass = config(500U, 707U, 0);
    eq_band_config_t mid = config(1000U, 1000U, 0);
    eq_band_config_t treble = config(8000U, 707U, 0);
    eq_coefficients_t coefficients;
    equalizer_t equalizer;
    uint32_t index;
    int32_t worst_error = 0;

    check(eq_design_biquad(EQ_FILTER_LOW_SHELF, &bass, &coefficients),
          "low shelf coefficients design");
    check(eq_design_biquad(EQ_FILTER_PEAKING, &mid, &coefficients),
          "peaking coefficients design");
    check(eq_design_biquad(EQ_FILTER_HIGH_SHELF, &treble, &coefficients),
          "high shelf coefficients design");
    check(initialize(&equalizer, bass, mid, treble), "zero-gain equalizer initializes");
    for (index = 0U; index < 5000U; ++index) {
        int16_t input_q15 = (int16_t)((int32_t)((index * 7919U) & UINT32_C(0xffff)) - 32768);
        int16_t output_q15 = eq_process_sample(&equalizer, input_q15);
        int32_t error = abs((int)output_q15 - (int)input_q15);
        if (error > worst_error) {
            worst_error = error;
        }
    }
    check(worst_error <= 5, "zero-gain cascade stays within 5 LSB");
    (void)printf("zero_gain_worst_error_lsb=%" PRId32 "\n", worst_error);
}

static void test_gain_response(void)
{
    uint64_t bass_boost = tone_energy_ratio(60U, config(500U, 707U, 12),
                                            config(1000U, 1000U, 0),
                                            config(8000U, 707U, 0));
    uint64_t mid_boost = tone_energy_ratio(1000U, config(500U, 707U, 0),
                                           config(1000U, 1000U, 12),
                                           config(8000U, 707U, 0));
    uint64_t treble_boost = tone_energy_ratio(12000U, config(500U, 707U, 0),
                                              config(1000U, 1000U, 0),
                                              config(8000U, 707U, 12));
    uint64_t bass_cut = tone_energy_ratio(60U, config(500U, 707U, -12),
                                          config(1000U, 1000U, 0),
                                          config(8000U, 707U, 0));
    uint64_t mid_out_of_band = tone_energy_ratio(10000U, config(500U, 707U, 0),
                                                 config(1000U, 1000U, 12),
                                                 config(8000U, 707U, 0));

    (void)printf("bass_60hz_plus6db_energy_permille=%" PRIu64 "\n", bass_boost);
    (void)printf("mid_1khz_plus6db_energy_permille=%" PRIu64 "\n", mid_boost);
    (void)printf("treble_12khz_plus6db_energy_permille=%" PRIu64 "\n", treble_boost);
    (void)printf("bass_60hz_minus6db_energy_permille=%" PRIu64 "\n", bass_cut);
    (void)printf("mid_10khz_out_of_band_energy_permille=%" PRIu64 "\n", mid_out_of_band);

    check(bass_boost >= 2800U && bass_boost <= 5700U,
          "bass boost approximates +6 dB at 60 Hz");
    check(mid_boost >= 2800U && mid_boost <= 5700U,
          "mid boost approximates +6 dB at 1 kHz");
    check(treble_boost >= 2800U && treble_boost <= 5700U,
          "treble boost approximates +6 dB at 12 kHz");
    check(bass_cut >= 170U && bass_cut <= 360U,
          "bass cut approximates -6 dB at 60 Hz");
    check(mid_out_of_band >= 800U && mid_out_of_band <= 1250U,
          "peaking band has near-unity out-of-band response");
}

static void test_validation_and_saturation(void)
{
    eq_coefficients_t coefficients;
    eq_band_config_t invalid = config(24000U, 1000U, 0);
    eq_band_config_t bass = config(500U, 707U, 24);
    eq_band_config_t mid = config(1000U, 1000U, 24);
    eq_band_config_t treble = config(8000U, 707U, 24);
    equalizer_t equalizer;
    eq_coefficients_t coefficient_sentinel;
    eq_coefficients_t coefficient_before;
    uint32_t index;

    (void)memset(&coefficient_sentinel, 0x3c, sizeof(coefficient_sentinel));
    coefficient_before = coefficient_sentinel;
    check(!eq_design_biquad(EQ_FILTER_PEAKING, &invalid, &coefficients),
          "reject Nyquist-frequency center");
    invalid = config(1000U, 499U, 0);
    check(!eq_design_biquad(EQ_FILTER_PEAKING, &invalid, &coefficients),
          "reject Q below documented minimum");
    invalid = config(499U, 1000U, 0);
    check(!eq_design_biquad(EQ_FILTER_LOW_SHELF, &invalid, &coefficients),
          "reject shelf corner below Q3.13 resolution floor");
    invalid = config(1000U, 1000U, 25);
    check(!eq_design_biquad(EQ_FILTER_PEAKING, &invalid, &coefficients),
          "reject gain above documented maximum");
    invalid = config(500U, 500U, 24);
    check(!eq_design_biquad(EQ_FILTER_HIGH_SHELF, &invalid, &coefficient_sentinel),
          "reject a quantized high-shelf coefficient outside the safe envelope");
    check(memcmp(&coefficient_before, &coefficient_sentinel, sizeof(coefficient_before)) == 0,
          "failed coefficient design leaves destination untouched");
    check(initialize(&equalizer, bass, mid, treble), "maximum boost initializes");
    for (index = 0U; index < 2000U; ++index) {
        (void)eq_process_sample(&equalizer, (index & 1U) != 0U ? INT16_MIN : INT16_MAX);
    }
    check(equalizer.total_saturation_count > 0U,
          "full-scale alternating input exercises saturating output");
    check(equalizer.total_saturation_count == equalizer.bass.saturation_count +
          equalizer.mid.saturation_count + equalizer.treble.saturation_count,
          "saturation counter equals section totals");
}

static void test_extreme_valid_designs(void)
{
    static const eq_filter_kind_t kinds[] = {
        EQ_FILTER_LOW_SHELF, EQ_FILTER_PEAKING, EQ_FILTER_HIGH_SHELF
    };
    static const uint32_t frequencies[] = {500U, 1000U, 23000U};
    static const uint16_t q_values[] = {500U, 10000U};
    static const int8_t gains[] = {-24, 24};
    size_t kind_index;
    size_t frequency_index;
    size_t q_index;
    size_t gain_index;
    unsigned designed = 0U;
    unsigned accepted = 0U;
    unsigned quantization_rejected = 0U;

    for (kind_index = 0U; kind_index < sizeof(kinds) / sizeof(kinds[0]); ++kind_index) {
        for (frequency_index = 0U;
             frequency_index < sizeof(frequencies) / sizeof(frequencies[0]);
             ++frequency_index) {
            for (q_index = 0U; q_index < sizeof(q_values) / sizeof(q_values[0]); ++q_index) {
                for (gain_index = 0U; gain_index < sizeof(gains) / sizeof(gains[0]); ++gain_index) {
                    eq_band_config_t edge = config(frequencies[frequency_index],
                                                   q_values[q_index], gains[gain_index]);
                    eq_coefficients_t coefficients;
                    bool is_representable = eq_design_biquad(kinds[kind_index], &edge, &coefficients);
                    if (is_representable) {
                        ++accepted;
                    } else {
                        ++quantization_rejected;
                    }
                    ++designed;
                }
            }
        }
    }
    (void)printf("extreme_design_combinations=%u accepted=%u quantization_rejected=%u\n",
                 designed, accepted, quantization_rejected);
    check(designed == 36U, "all extreme combinations were exercised");
    check(accepted >= 24U, "most extreme combinations remain representable and stable");
    check(quantization_rejected > 0U, "unsafe quantized edge cases are rejected");
}

static void test_init_is_transactional(void)
{
    eq_band_config_t bass = config(500U, 707U, 0);
    eq_band_config_t mid = config(1000U, 1000U, 0);
    eq_band_config_t treble = config(8000U, 707U, 0);
    equalizer_t before;
    equalizer_t after;

    (void)memset(&before, 0x5a, sizeof(before));
    after = before;
    treble.frequency_hz = 24000U;
    check(!eq_init(&after, SAMPLE_RATE_HZ, &bass, &mid, &treble),
          "reject invalid band during multi-band initialization");
    check(memcmp(&before, &after, sizeof(before)) == 0,
          "failed initialization leaves active object untouched");
}

int main(void)
{
    test_cordic_cardinals();
    test_coefficients_and_unity();
    test_gain_response();
    test_validation_and_saturation();
    test_extreme_valid_designs();
    test_init_is_transactional();
    (void)printf("checks=%u failures=%u\n", checks, failures);
    return (failures == 0U) ? EXIT_SUCCESS : EXIT_FAILURE;
}
