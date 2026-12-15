# Acceptance checks

- The first-order polynomial terms preserve input-tone peak amplitudes.
- The second-order expansion produces the expected RF-LO difference tone and amplitude.
- The 2fRF-fLO and 3fLO-2fRF examples appear at their calculated frequencies and polynomial orders.
- In-band classification separates the configured desired IF from other lines.
- Zero tone amplitude removes RF/LO cross products; a constant polynomial coefficient appears at DC.
- Invalid frequencies, IF bounds, and coefficient lengths are rejected.
- CLI writes a product CSV, JSON summary, and spectrum SVG.
- An isolated LO-amplitude mutant must fail the analytic second-order conversion amplitude test.
