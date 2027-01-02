# Reflection per frequency

With current `I` positive into the load and line impedance `Z0`, the two waves are

`a = (V + Z0 I)/2` (going to the load) and `b = (V − Z0 I)/2` (coming back).

The last full period of both is resampled to evenly spaced points and split into harmonics with a Fourier transform. For harmonic `k`:

- reflection coefficient `Γ = b_k/a_k`
- standing wave ratio `(1 + |Γ|)/(1 − |Γ|)`, infinite when everything comes back
- load impedance `Z0 (1 + Γ)/(1 − Γ)`

Because the period is complete, no window function is needed and frequencies do not leak into each other. Harmonics below 1 % of the strongest incident one are left out, and so is the upper half of the spectrum, where straight lines between samples are not accurate enough. The share of returned power is `Σ|b_k|²/Σ|a_k|²` without the steady part.

The record is refused if the last two periods differ by more than 1 % of the signal. Then it has not settled, or the period is wrong.

For the example, a resistor `Z0` beside a capacitor `C`, theory gives `Γ = −jωCZ0/(2 + jωCZ0)`.

## Limits

One measuring point cannot tell where along a line a fault sits, or separate several echoes. The line impedance is one real number. The circuit is simulated.
