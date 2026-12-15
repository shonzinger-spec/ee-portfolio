# Model assumptions and boundaries

## Signal chain

The sample rate is a configurable integer multiple of nominal frequency (80 samples per 60 Hz cycle in the examples). Each phase is generated as a balanced sinusoid with a discontinuous prefault-to-fault phasor step. A one-cycle cosine Fourier estimate returns an RMS phasor once a full window exists. The relay forms the phase-A ratio `Zapp = Va / Ia` and applies the forward mho characteristic.

The mho circle has center `Zreach/2` and radius `|Zreach|/2`, so it passes through the origin and the reach point. The examples use reaches of 0.8, 1.2, and 2.0 times a synthetic `5 + j40 ohm` line. Independent zone timers use example delays of 0, 0.3, and 0.8 s. Those values only exercise zone selection and coordination behavior; they are not recommended settings.

## Synthetic quantities

The pre-fault phase voltage and current magnitudes are 132.8 kV and 500 A. During a modeled balanced fault, current is set to 5 kA and voltage is set to current times the selected line fraction plus fault resistance. This is a transparent signal fixture, not a solved power network. The fault inception is abrupt and does not model decaying DC offset, frequency deviation, CT/CVT response, saturation, harmonics, or source dynamics.

## What is excluded

- Ground and phase loop compensation, zero/negative sequence networks, mutual coupling, and unbalanced faults.
- Directional polarization, memory voltage, power-swing blocking, load encroachment, weak-infeed logic, communications, autoreclosing, breaker failure, and output contacts.
- CT/VT saturation and transients, instrument-transformer burden, harmonics/interharmonics, off-nominal frequency tracking, relay hardware timing, and trip circuit operation.
- Utility-specific reach coordination, security/reliability studies, settings validation, and compliance with IEEE/IEC requirements.

IEEE C37.113 covers application concerns well beyond this reduced example, and commercial line relays provide multiple phase/ground elements and characteristics. The simulator is solely an educational illustration of sampled Fourier phasors and forward mho-zone timing.
