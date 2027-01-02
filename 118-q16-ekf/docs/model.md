# Fixed-point model and limitations

## State and measurements

The state is `x=[offset_delta_uV, drift_uV_per_sample]`. The process model is `x[k+1]=[[1,1],[0,1]] x[k] + w`. The two channels read `h0=x0` and `h1=x1+x0²/4096`, so the Jacobian is `[[1,0],[2·x0/4096,1]]`. Values are microvolts relative to a calibration point.

## Arithmetic

Numbers are signed Q16.16: steps of 0.000015, limits of ±32,768. Products are formed in 64 bits and rounded once, to the nearest. Every result that does not fit is counted.

- The square `x0²` is divided by 4096 before it is stored. It fits up to an offset of about 11,585 µV.
- The gain is `P Hᵀ adj(S) / det(S)`. Numerator and determinant stay in 64 bits, and the division comes last. An explicit inverse would lose precision, because its entries are very small at large offsets.
- The covariance is updated in Joseph form and made symmetric afterwards.

A step works on copies. If anything does not fit, or `S` has no inverse, it returns false and keeps the previous state. The caller must decide what to do then, for example start again.

## Start

`q16_ekf_init` starts at zero with a spread of 10 µV. From there, offsets above about 5,000 µV make the first estimate jump so far that the second step does not fit. `q16_ekf_init_at` starts at the first reading and avoids this.

## Checks

The tests run the same filter in floating point for offsets from −11,000 to 11,000 µV and 1,000 steps each. State and covariance stay within 0.005 µV and 0.001. The covariance stays symmetric and positive.

## Limits

- A fixed two-state model with one invented curve, not a general filter.
- Simulated signals only; no real sensor data.
- The default noise settings are examples. They expect more noise than the simulation has.
- 64-bit integer division is slow on small processors. Time and code size were not measured.
