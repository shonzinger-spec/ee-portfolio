# OPUS REVIEW REQUIRED — Prompt 8

Status: **PENDING independent review.** This checklist is a request, not an approval.

Please inspect `imu_ekf/filter.py`, `imu_ekf/simulation.py`, `imu_ekf/config.py`, the tests, and `docs/spec.md`.

1. Re-derive the body-rate Euler kinematics, continuous Jacobian, gravity-vector measurement, and measurement Jacobian, including signs and axis conventions.
2. Verify midpoint state propagation and its analytic discrete Jacobian, including transactional rejection at the pitch guard, near the allowed `dt` and pitch limits.
3. Audit process noise units, all three gyro-bias errors in the moving case, gyro-bias random walk, adaptive accelerometer variance scaling, Kalman gain solve, Joseph covariance update, and covariance symmetry/PSD behavior.
4. Challenge roll/pitch behavior near the Euler singularity and clarify the limits of gyro-z bias observability without yaw reference.
5. Re-run `make clean validate robustness`; independently test several sample rates, random seeds, static/dynamic trajectories, sensor saturation, and severe linear acceleration that does not produce a large acceleration-norm error.
6. Check that the reported EKF improvement is limited to this seeded synthetic model and is not represented as clinical, flight-control, aircraft, or hardware validation.
7. Report findings with file/line references and mark this request approved only after review is complete.
