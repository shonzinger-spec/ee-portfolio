# Q16.16 fixed-point EKF

Pure C fixed-point extended Kalman filter for a two-state microvolt-scale drift model. It uses Q16.16 arithmetic, saturation counting, explicit 2×2 matrix inversion, nonlinear measurement prediction/Jacobian, Joseph covariance update, and no dynamic allocation.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

State and measurement values are residual microvolts relative to a nominal sensor calibration point, not absolute volts. The format's integer range is about ±32768 in those units. See [model and limits](docs/model.md); this is a reference implementation, not MCU-qualified signal processing. **Opus review is required before considering it verified.**
