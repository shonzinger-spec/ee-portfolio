# Fixed-point model and limitations

## State and measurements

The state is `x=[offset_delta_uV, drift_uV_per_sample]`. The process model is `x[k+1]=[[1,1],[0,1]] x[k] + w`, and covariance prediction uses the same constant-drift transition. The nonlinear two-channel measurement is `h0=x0`, `h1=x1+x0²/4096`; its Jacobian is `[[1,0],[2*x0/4096,1]]`. Values are residual microvolts relative to a nominal calibration point, so Q16.16 can represent sub-microvolt fractions while its integer range remains within signed 16-bit units.

The update builds the 2×2 innovation covariance, explicitly inverts it, computes the Kalman gain, applies the state correction, and updates covariance in Joseph form. Arithmetic uses signed 64-bit intermediates, saturating 32-bit Q16.16 results, and a saturation counter. Singular inversion and division by zero are reported as failure.

## Limits

- This is a fixed two-state model and one synthetic nonlinear measurement function, not a generic matrix EKF or sensor-specific calibrated filter.
- Q16.16 signed range is approximately −32768 to +32767.999 in the chosen microvolt units; absolute sensor voltage must be removed as a reference offset before filtering.
- Covariance scale and nonlinear coefficient are example parameters. No physical sensor dataset, floating-point oracle, or accuracy claim beyond the deterministic synthetic test is supplied.
- Multiplication/division truncation, saturation, finite precision, and covariance positive-semidefiniteness require independent review for production use.
- The implementation uses 64-bit intermediate operations; timing and library support must be assessed on the selected 8/16-bit MCU.
