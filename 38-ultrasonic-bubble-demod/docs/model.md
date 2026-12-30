# Signal model and limits

The example generates a 1 MHz sinusoidal acoustic carrier sampled at 8 MHz, adds a DC ambient offset and seeded white noise, then models a 10 ms bubble interval as a large receive-amplitude reduction and a phase shift. These are qualitative injected effects, not empirically calibrated transfer functions for an air bubble, tubing type, fluid, piezoelectric transducer, or pump.

The demodulator mixes the real signal with coherent local cosine/sine references and averages each whole carrier cycle. This integrate-and-dump block acts as a simple low-pass detector and decimator. It assumes the carrier and sample clock are coherent and stable; no carrier-frequency tracking, clock drift correction, equalization, bandpass filter design, or hardware ADC quantization is included.

Detection works on I/Q averaged over 0.1 ms blocks. The first 40 ms give a reference amplitude and phase, but only if the amplitude is within 30% of a level measured with the line known to be full of fluid. Otherwise air or a dead sensor at start-up would be learned as normal.

| Condition, for five blocks in a row | Reported cause |
|---|---|
| Amplitude down by 5%, or phase changed by 0.1 rad, from the reference (more if the baseline is noisy) | 1 |
| Amplitude more than 30% from the fluid level | 2 |
| Half of the readings in a block missing | 3 |

The alarm clears after five good blocks. The reference follows slow drift with a 50 ms time constant, but stops as soon as half the alarm limit is reached, and it can never move the fixed 30% limit. These times suit a 160 ms record; a real sensor drifts over minutes and would use a much longer constant. Alarm times are when the deciding block has been received.

It is a change detector on synthetic data, not a clinically meaningful bubble-size or air-volume threshold. It does not add up air volume or latch the alarm; a pump would need both. False-alarm behavior is not validated across tubing, fluid, installation, temperature, or pump populations.

Ultrasonic air-in-line detectors commonly observe changes in received amplitude when air interrupts acoustic transmission, and published work notes attenuation/acoustic shadow effects. This project uses that qualitative concept only. See `docs/references.md`.
