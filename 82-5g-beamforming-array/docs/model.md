# Array model

The uniform linear array is centered on the x axis. Element `n` has position `x_n = (n - (N-1)/2)d`; `d` is given in wavelengths. Broadside is 0 degrees and a direction at angle `theta` has x-direction cosine `sin(theta)` in the principal plane.

The field is `AF(theta) = (1/N) sum_n exp(j(2 pi x_n/lambda sin(theta) + phi_n))`. The continuous excitation command is `phi_n = -2 pi x_n/lambda sin(theta_steer)`, expressed in degrees before phase wrapping and hardware quantization. Therefore the propagation phase is cancelled at the commanded scan direction. The array factor depends on phase differences, so centering the array changes the absolute phase reference but not its pattern.

Phase commands are rounded to one of `2^B` equally spaced phase states and wrapped to `[0, 360)`. The signed phase quantization error is reported in `[-180, 180)`. The geometric equivalent relative delay is `tau_n = x_n sin(theta_steer)/c`; it is provided as an interpretable reference and is not applied as a true-time-delay control input. Fixed phase shifts represent a narrowband model; frequency-dependent beam squint is not calculated.

The principal-plane sweep spans -90 to +90 degrees. It is used for the plot and CSV only. The summary searches in `sin(theta)` with at least 20 points per null width, then refines the peak and the two half-power points. The strongest other lobe is anything outside the first nulls around the commanded angle. Full-strength copies (grating lobes) lie at `sin(theta) = sin(theta_steer) + k lambda/d` for whole `k`. The summary warns about them, about any other lobe within 10 dB, and about a beam that runs past the end of the array.

Power at the commanded angle is compared with perfect phases, so the loss from phase rounding is visible. The full-sphere SVG treats elements as isotropic. It turns one curve, with extra points near the beam, about the array axis. Consequently, the 3D surface has a conical sheet of peak response about the linear array axis; a real element pattern would multiply the array factor and can change this shape significantly.

## External references

- Analog Devices, [Phased Array Antenna Patterns — Part 1](https://www.analog.com/en/resources/analog-dialogue/articles/phased-array-antenna-patterns-part1.html), explains array-factor steering with progressive phase and distinguishes the element pattern from array factor.
- Analog Devices, [Part 2: Grating Lobes and Beam Squint](https://www.analog.com/en/resources/analog-dialogue/articles/phased-array-antenna-patterns-part2.html), discusses spacing-dependent grating lobes and phase-shifter beam squint.
- MathWorks, [Element and Array Radiation and Response Patterns](https://www.mathworks.com/help/phased/ug/element-and-array-radiation-patterns-and-responses.html), describes the total pattern as the product of element pattern and array factor.
