#include "equalizer.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

#define DEMO_SAMPLE_RATE_HZ 48000U
#define DEMO_SAMPLES 6000U
#define DEMO_SETTLE_SAMPLES 3000U
#define DEMO_AMPLITUDE_Q15 6000

static const uint32_t sweep_frequency_hz[] = {
    40U, 60U, 100U, 200U, 400U, 800U, 1000U, 1600U, 2500U,
    4000U, 6000U, 8000U, 10000U, 12000U, 14000U, 16000U,
    18000U, 20000U, 22000U
};

static bool make_default_equalizer(equalizer_t *equalizer)
{
    const eq_band_config_t bass = {DEMO_SAMPLE_RATE_HZ, 500U, 707U, 12};
    const eq_band_config_t mid = {DEMO_SAMPLE_RATE_HZ, 1000U, 1000U, -6};
    const eq_band_config_t treble = {DEMO_SAMPLE_RATE_HZ, 8000U, 707U, 8};
    return eq_init(equalizer, DEMO_SAMPLE_RATE_HZ, &bass, &mid, &treble);
}

int main(void)
{
    size_t sweep_index;
    equalizer_t equalizer;

    if (!make_default_equalizer(&equalizer)) {
        (void)fprintf(stderr, "default equalizer configuration rejected\n");
        return EXIT_FAILURE;
    }
    (void)printf("frequency_hz,input_energy_q30,output_energy_q30,saturations\n");
    for (sweep_index = 0U;
         sweep_index < sizeof(sweep_frequency_hz) / sizeof(sweep_frequency_hz[0]);
         ++sweep_index) {
        uint64_t input_energy_q30 = 0U;
        uint64_t output_energy_q30 = 0U;
        uint32_t phase_increment_q32;
        uint32_t sample_index;
        uint32_t frequency_hz = sweep_frequency_hz[sweep_index];

        if (!make_default_equalizer(&equalizer)) {
            return EXIT_FAILURE;
        }
        phase_increment_q32 = (uint32_t)(((uint64_t)frequency_hz << 32) /
                                          DEMO_SAMPLE_RATE_HZ);
        for (sample_index = 0U; sample_index < DEMO_SAMPLES; ++sample_index) {
            uint32_t phase_q32 = phase_increment_q32 * sample_index;
            int16_t cosine_q15;
            int16_t sine_q15;
            int16_t input_q15;
            int16_t output_q15;
            uint64_t input_square;
            uint64_t output_square;

            eq_sincos_turn_q15(phase_q32, &cosine_q15, &sine_q15);
            input_q15 = (int16_t)(((int32_t)DEMO_AMPLITUDE_Q15 * sine_q15) / 32768);
            output_q15 = eq_process_sample(&equalizer, input_q15);
            if (sample_index >= DEMO_SETTLE_SAMPLES) {
                input_square = (uint64_t)((int32_t)input_q15 * input_q15);
                output_square = (uint64_t)((int32_t)output_q15 * output_q15);
                input_energy_q30 += input_square;
                output_energy_q30 += output_square;
            }
        }
        (void)printf("%" PRIu32 ",%" PRIu64 ",%" PRIu64 ",%" PRIu32 "\n",
                     frequency_hz, input_energy_q30, output_energy_q30,
                     equalizer.total_saturation_count);
    }
    return EXIT_SUCCESS;
}
