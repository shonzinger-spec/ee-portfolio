# Model and limits

The simulator follows a common research-level signal-processing decomposition: short-time spectral analysis, frequency-channel envelopes, strongest-band selection, envelope compression, and an abstract sequence of channel events. Published descriptions of n-of-m strategies describe selecting the N largest envelopes from M filterbank outputs; this project uses that as a teaching pattern, not as an implementation of any commercial sound processor ([review and study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6296909/), [open-access signal-processing overview](https://pmc.ncbi.nlm.nih.gov/articles/PMC4236803/)).

## Processing steps

1. Generate one deterministic 16 kHz mono signal from modulated tones plus seeded Gaussian noise. It contains no speech or recorded biological data.
2. Analyze overlapping 256-sample Hann-windowed frames every 128 samples. The frame-end timestamp denotes when a complete frame is available.
3. Divide the configured 250–7500 Hz range into 12 logarithmically spaced bands. Every band must contain at least one FFT bin. Add the one-sided power of the bins in each band; the square root is the RMS value of the sound in that band, whatever the band's width.
4. Ignore bands below 0.005 RMS. Select up to six of the rest by descending envelope with channel index as a deterministic tie-break. Output order is ascending channel index for stable scheduling.
5. Map each selected envelope through a bounded logarithmic curve into an abstract [0, 1] level, reaching 1 at 0.25 RMS. This level has no current or charge units and no patient fitting.
6. Emit non-overlapping abstract event records separated by a configurable slot interval. These are data records for inspection only; they do not encode implant pulses.

## Deliberate omissions

There is no clinical map, electrode geometry, current steering, charge balancing, pulse width, amplitude in milliamps, stimulation rate target, implant telemetry, safety interlock, speech-intelligibility measure, or hardware interface. The implementation is not a medical device, validated vocoder, manufacturer strategy, or a recommendation for any individual. The small FFT bands and tone mixture are deliberately simplified; results must not be interpreted as hearing outcomes.
