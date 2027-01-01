# Polynomial mixer expansion

The input is `x(t) = A_RF cos(2 pi f_RF t) + A_LO cos(2 pi f_LO t)`. The static output model is `y(t) = sum(k=0..7) a_k x(t)^k`. Each cosine is represented as two complex Fourier coefficients at positive and negative frequency, each with half its peak amplitude. Repeated sparse convolution of those four tone coefficients generates the exact frequencies and coefficients for each polynomial order. Terms with negative signed frequency are the conjugate half of the real signal and are omitted when assembling positive-frequency lines. DC terms are retained. For a positive-frequency complex coefficient `C`, the real sinusoid peak amplitude is `2|C|`; DC is `|C|`.

Frequency lines within the configured tolerance are combined. Every row lists all polynomial orders and mixing expressions that contributed to that physical frequency. Peak voltage is reported in volts; dBV uses a 1 V peak reference (`20 log10(Vpeak/1 V)`). The desired IF is the absolute RF-LO difference. A line is called an in-band spur only when it lies in the configured IF band and is not the desired IF. At the wanted IF, the fRF - fLO term and everything else are also reported separately, because coinciding products cannot be filtered out. They are added in phase with their signs, as for inputs that start together.

For each term with `m` of the input and `n` of the LO, an input at `(±IF − n fLO)/m` also comes out at the wanted IF. `m = 1, n = −1` gives the image, `2 fLO − fRF`; `m = 2, n = −2` gives the half-IF response. Levels assume the same input strength as the wanted signal. In-band marking is frequency classification only; it does not simulate an IF filter.

Default coefficient values are synthetic and are not fit to a named device. No frequency response or phase memory exists in this memoryless model, so it is not a measured conversion gain, compression point, intercept point, or receiver sensitivity predictor. The output `spectrum.svg` shows all positive-frequency outputs on a logarithmic frequency axis and the configured IF region on a separate linear zoom.

## References

- Analog Devices, [X- and Ku-Band Small Form Factor Radio Design](https://www.analog.com/en/resources/technical-articles/2017/07/06/00/57/x-and-ku-band-small-form-factor-radio-design.html), gives the mixer spur-frequency form `m × RF ± n × LO`.
- Analog Devices, [High-Speed Design Techniques, Section 3](https://www.analog.com/media/en/training-seminars/design-handbooks/High-Speed-Design-Techniques/Section3.pdf#page=48), discusses nonlinear mixer input stages producing intermodulation products and the need for a linear RF input section.
