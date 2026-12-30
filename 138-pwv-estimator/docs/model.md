# Model and limits

## Generated sensor signals

The examples synthesize 500 Hz proximal and distal pulse trains from seeded beat-time jitter, morphology-specific rise/decay curves, baseline wander, and additive noise. The distal events are shifted by a configured synthetic delay. The path length and delay are known only because this is a simulation. No vascular physiology or patient cohort is modeled.

## Measurement pipeline

1. A causal 14 ms moving average (seven samples at 500 Hz) reduces independent noise. The same filter is applied to both channels.
2. Each signal's autocorrelation gives its beat period. If either signal does not repeat (correlation below 0.5), the rates differ by more than 10%, or the rate is above 150 beats per minute, there is no result.
3. A local-peak detector ignores peaks closer than 0.6 of the beat period.
4. The foot is where the signal crosses 10% of the way from its local baseline to the peak. The search runs back from the peak for at most 0.12 s, so a noise spike before the pulse is not mistaken for it.
5. The crossing is interpolated with a local cubic polynomial. At 500 Hz and 16× upsampling, the grid spacing is 125 µs. An upsampling factor of 1 is linear interpolation, reported for comparison.
6. Each proximal foot is paired with the first distal foot within 0.5 s and 0.9 of a beat (plus 30 ms), without using the configured delay. A delay longer than that cannot be told from one a beat shorter, so the generator refuses it.
7. Synthetic velocity is path length divided by the mean delay.

The filter and threshold create a morphology-dependent bias of about 4 ms. The grid spacing is numerical resolution, not measurement accuracy. The noisy scenario shows larger error and missed matches.

## Excluded clinical interpretation

There is no subject-specific path-length measurement, sensor calibration, waveform quality assessment, arrhythmia/motion robustness, arterial physiology model, reference device comparison, cohort validation, uncertainty calibration, diagnosis, or treatment recommendation. Synthetic velocity is not a clinical stiffness result. Nothing here supports patient use.
