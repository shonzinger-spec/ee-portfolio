# Acceptance checks

- The first-order polynomial terms preserve input-tone peak amplitudes.
- The second-order expansion produces the expected RF-LO difference tone and amplitude.
- The 2fRF-fLO and 3fLO-2fRF examples appear at their calculated frequencies and polynomial orders.
- In-band classification separates the configured desired IF from other lines.
- Every line matches the Fourier spectrum of the simulated waveform in nine cases.
- Products that land on the wanted IF are reported separately and produce a warning.
- Each listed unwanted input that fits the test grid really comes out at the wanted IF.
- Zero tone amplitude removes RF/LO cross products; a constant polynomial coefficient appears at DC.
- Invalid frequencies, IF bounds, and coefficient lengths are rejected.
- CLI writes a product CSV, JSON summary, and spectrum SVG.
- Each of twenty single-rule faults must make a test fail.
