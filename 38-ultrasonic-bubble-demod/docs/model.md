# Signal model and limits

The example generates a 1 MHz sinusoidal acoustic carrier sampled at 8 MHz, adds a DC ambient offset and seeded white noise, then models a 10 ms bubble interval as a large receive-amplitude reduction and a phase shift. These are qualitative injected effects, not empirically calibrated transfer functions for an air bubble, tubing type, fluid, piezoelectric transducer, or pump.

The demodulator mixes the real signal with coherent local cosine/sine references and averages each whole carrier cycle. This integrate-and-dump block acts as a simple low-pass detector and decimator. It assumes the carrier and sample clock are coherent and stable; no carrier-frequency tracking, clock drift correction, equalization, bandpass filter design, or hardware ADC quantization is included.

Detection uses a quiet pre-event baseline. Amplitude and wrapped phase deviations are divided by robust median-absolute-deviation noise estimates, then combined as the maximum of the two scores. An alarm requires a configurable number of consecutive envelope samples to exceed a z-score threshold. It is a statistical change detector on synthetic data, not a clinically meaningful bubble-size or air-volume threshold, and its false-alarm behavior is not validated across tubing, fluid, installation, temperature, or pump populations.

Ultrasonic air-in-line detectors commonly observe changes in received amplitude when air interrupts acoustic transmission, and published work notes attenuation/acoustic shadow effects. This project uses that qualitative concept only. See `docs/references.md`.

## Opus review required

Review the I/Q sign convention, coherent demodulation and decimation, phase wrapping, robust baseline variance estimates, threshold/consecutive-sample logic, and synthetic event generator. Confirm no clinical sensitivity, safety, or performance claims are inferred.
