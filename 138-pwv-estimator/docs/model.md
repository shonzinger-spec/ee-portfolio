# Model and limits

## Generated sensor signals

The examples synthesize 500 Hz proximal and distal pulse trains from seeded beat-time jitter, morphology-specific rise/decay curves, baseline wander, and additive noise. The distal events are shifted by a configured synthetic delay. The path length and delay are known only because this is a simulation. No vascular physiology or patient cohort is modeled.

## Measurement pipeline

1. A causal seven-sample moving-average FIR reduces independent high-frequency sample noise. The same filter is applied to both channels.
2. A local-peak detector applies a refractory interval to identify pulse cycles.
3. Around each detected peak, a baseline-relative 10% rising threshold is estimated; a bounded local upstroke search rejects older pulses and baseline crossings.
4. The rising threshold crossing of `signal - threshold` is interpolated using a local cubic polynomial on an upsampled grid. At 500 Hz and 16× upsampling, the nominal grid spacing is 125 µs.
5. Proximal and distal feet are paired in temporal order without using the configured truth delay. Transit intervals are reported individually and as an aggregate; synthetic path length divided by mean transit time is included only as a model output.

The filter and thresholding create morphology-dependent bias. The reported grid spacing is numerical resolution, not measurement accuracy. The noise scenario intentionally shows greater error and missed matches.

## Excluded clinical interpretation

There is no subject-specific path-length measurement, sensor calibration, waveform quality assessment, arrhythmia/motion robustness, arterial physiology model, reference device comparison, cohort validation, uncertainty calibration, diagnosis, or treatment recommendation. Synthetic velocity is not a clinical stiffness result. Nothing here supports patient use.
