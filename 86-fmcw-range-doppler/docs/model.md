# FMCW model and processing

The chirp is a linear up-sweep with slope `S = B/Tc`. For a stationary target at range `R`, round-trip delay is `2R/c` and the dechirped fast-time beat frequency is `fb = 2 S R / c`. Monostatic target Doppler is modeled as `fd = 2 v_closing / lambda`; positive velocity means closing. The IF cube is generated as the sum of target tones `A exp(j 2 pi (fb n/fs + fd m Tc))` plus seeded complex Gaussian noise, where `n` indexes samples within a chirp and `m` indexes chirps.

This is a reduced-order analytic IF model. It does not sample the RF carrier or construct the delayed RF waveform sample by sample. Doppler stays in slow time instead of being coupled into the fast-time beat; target range is held constant across the coherent processing interval. There is no antenna pattern, propagation loss, multipath, clutter, chirp nonlinearity, phase noise, or interference.

A Hann window is applied on fast and slow time. A forward iterative radix-2 FFT is then applied across fast-time samples for each chirp, followed by a second FFT across chirps for each nonnegative range bin; the Doppler axis is fftshifted. Magnitudes are normalized by the product of the two window sums. Range and closing-velocity axes use `R = fb c/(2S)` and `v = fd lambda/2`. The average noise power per cell is the median cell power divided by `ln 2`, which a few targets hardly change. The threshold is `sqrt(noise * ln(cells / false alarms per map))`, because noise power in a cell follows an exponential distribution. One noise level is used for the whole map.

A peak between cells is located from its larger neighbor: for a Hann window, `offset = (2a - 1)/(1 + a)`, where `a` is the neighbor's level relative to the peak. The same window formula gives what each found peak spills into every other cell. A candidate must be twice the sum of those.

Closing speed is known only within one span of `lambda/(2 Tc)`, 48.7 m/s here. Faster objects fold over to the other side.

## References

- MathWorks, [Convert beat frequency to range](https://www.mathworks.com/help/phased/ref/beat2range.html) and [convert range to beat frequency](https://www.mathworks.com/help/phased/ref/range2beat.html), documents the FMCW slope/beat/range relation.
- MathWorks, [Range-Doppler Response](https://www.mathworks.com/help/phased/ug/range-doppler-response.html), describes range-Doppler processing and peak detection.
- MathWorks, [Doppler shift and pulse-Doppler processing](https://www.mathworks.com/help/phased/ug/doppler-shift-and-pulse-doppler-processing.html), describes Doppler frequency to radial speed conversion and sign convention.
