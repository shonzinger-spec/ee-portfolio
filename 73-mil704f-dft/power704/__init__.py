"""power704 - MIL-STD-704F-style 115 V AC variable-frequency power
quality profiler.

Synthesizes a 360-800 Hz, 115 Vrms aircraft AC bus waveform with
generator switching noise, DC offset and non-linear-load harmonics;
measures it with a high-resolution zero-padded DFT (Hann window +
parabolic peak interpolation for the fundamental, Goertzel bins for the
harmonics); and flags out-of-spec voltage / frequency / THD / single
harmonic / DC content against a disclosed simulated limit table.
Simulated monitor - no aircraft power system, no MIL-STD-704F
compliance claim.
"""

from .waveform import (clean_wave, noisy_wave, vrms)
from .dft import (dc_component, estimate_frequency, harmonic_amplitudes,
                  spectrum, thd)
from .limits import (LIMITS, evaluate)

__all__ = ["LIMITS", "clean_wave", "dc_component", "estimate_frequency",
           "harmonic_amplitudes", "noisy_wave", "spectrum", "thd",
           "vrms", "evaluate"]
