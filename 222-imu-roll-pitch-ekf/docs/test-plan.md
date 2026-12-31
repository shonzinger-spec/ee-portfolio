# Acceptance checks

- [x] Turns match the exact rotation at any step length.
- [x] The error transition and measurement slope match finite differences.
- [x] Uncertainty growth and one correction match hand formulas; covariance stays symmetric and nonnegative.
- [x] A still device finds its tilt and level gyro biases in ordinary, vertical and upside-down attitudes.
- [x] A loop, a roll, free fall and 5 to 15 second pushes stay within stated limits, and the error clears afterwards.
- [x] The 30-second push is pinned as a known failure.
- [x] Without pushes or vibration, the claimed uncertainty agrees with the actual error.
- [x] The smooth 60 s case beats accelerometer-only and gyro-only estimates, also at 50, 100 and 200 Hz with three seeds.
- [x] Bad readings, time steps and settings are refused without changing the filter.
- [x] Twenty-two planted faults are each caught by a test.
- [ ] Real sensor data.
