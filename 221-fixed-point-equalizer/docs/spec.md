# Prompt 4 specification

## Interface and numeric formats

The library accepts signed 16-bit Q1.15 audio samples and emits signed 16-bit Q1.15 samples. Each band stores five normalized biquad coefficients as signed Q3.13 `int16_t` values: `b0`, `b1`, `b2`, `a1`, `a2`. The denominator's leading coefficient is normalized to one. A multiply accumulates in signed 64-bit storage, rounds to nearest with ties away from zero, divides by 2^13, and saturates to the Q1.15 interval before state is updated.

The cascade order is bass low shelf, mid peaking EQ, then treble high shelf. Shelf slope is fixed at S=1. Gain is selected in 0.5 dB increments from -12 dB to +12 dB. Peaking Q is selected in milli-Q units from 0.500 to 10.000.

## Coefficient design

For center frequency `f0`, sample rate `fs`, and angular frequency `w0 = 2*pi*f0/fs`, fixed-point CORDIC produces `cos(w0)` and `sin(w0)`. The gain amplitude parameter `A=10^(G/40)` comes from a read-only Q1.15 table. Peaking sections use `alpha=sin(w0)/(2Q)`. Shelf sections use `alpha=sin(w0)/sqrt(2)` and `beta=2*sqrt(A)*alpha`. These are the RBJ cookbook peaking and S=1 shelf equations. The numerator and denominator terms are formed in Q15-like widened integers, normalized by the computed `a0`, and rounded into Q3.13.

To keep low-frequency pole sums resolvable in Q3.13 at the supported sample rates, the center frequency must be at least `max(20 Hz, floor(fs/96))` and strictly below Nyquist. This is a quantization constraint, not an acoustic recommendation. Invalid bands are rejected before an equalizer instance is modified. A band that passes basic parameter limits may also be rejected if Q3.13 quantization pushes any coefficient out of range or makes its denominator fail the stability test; this currently occurs for some high-shelf +12 dB combinations.

## Runtime safety

- No floating-point types or math-library calls are used in `src/` or `tests/`.
- All intermediate sample products use `int64_t`; state is updated only after output saturation.
- CORDIC uses a portable explicit arithmetic-right-shift helper rather than relying on implementation-defined right shift of negative values.
- A second-order Jury check rejects quantized denominator coefficients that are not strictly stable.
- Each section and the full cascade count saturations; reset clears state and counters without changing coefficients.

## Evidence limits

The host sweep and tests validate this integer model at its default parameter set and selected edge cases. They do not establish a CPU-cycle budget, target compiler behavior, MCU audio quality, real-time deadlines, or hardware performance. Q3.13's low-frequency resolution tradeoff should be reviewed before changing the supported sample-rate and corner-frequency envelope.
