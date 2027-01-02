# Acceptance checklist

- [x] Pure C Q16.16 state, covariance, measurement and update operations.
- [x] Rounded add, subtract, multiply and divide, with a count of results that do not fit.
- [x] 2×2 inverse that is exact to the last digit or refused.
- [x] Nonlinear two-state filter with Jacobian and Joseph covariance update.
- [x] Whole runs agree with a floating-point version over the stated range.
- [x] A step that does not fit changes nothing and is reported.
- [x] Strict C11 and sanitizer builds.
- [x] Twenty-one planted faults are caught by the tests.
- [ ] A real sensor recording and timing on the chosen microcontroller.
