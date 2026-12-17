# Six-Axis IMU Roll/Pitch EKF

## In plain words

**How can a device estimate tilt when its rotation sensor slowly drifts?**

1. The estimator integrates gyroscope readings to follow fast turns. Even a small constant offset accumulates into an angle error.
2. Accelerometer measurements provide a reference for the direction of gravity. The filter uses the difference from its prediction to correct tilt and estimate sensor bias.
3. Compare estimated roll and pitch with the known simulated angles over time. The long-term gap shows whether the filter is removing drift.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#222)** · [View the source code](imu_ekf/__main__.py)

The boards tilt by the true and estimated roll angles. Compare their edges during rapid motion.

[![IMU attitude estimation · True roll and EKF · Time (s)](../docs/motion/222.gif)](https://shonzinger-spec.github.io/ee-portfolio/#222)

**Reading the results**

Compare estimated roll with the known simulated angle, then inspect the pitch and measurement-weight plots. The robustness table repeats the experiment with different sample rates and noise realizations. Gravity provides a reference for tilt but cannot establish heading by itself.

## Implementation

This project simulates a flight-controller six-axis MEMS IMU and estimates gravity-referenced roll and pitch with an Extended Kalman Filter. It estimates three body-axis gyro biases, propagates nonlinear Euler-angle dynamics, integrates each sensor interval with midpoint substeps no longer than 5 ms, composes analytic discrete-step Jacobians, and inflates accelerometer measurement covariance when acceleration magnitude departs from gravity. A step that would cross the Euler pitch guard is rejected transactionally.

## Simulation output

![Attitude estimate](docs/attitude_estimate.png)

![Measurement weight](docs/measurement_weight.png)

## Run

```sh
python3 -m pip install -r requirements.txt
make validate
```

`make validate` runs the deterministic pytest suite and the default 60-second synthetic replay. The replay writes `docs/attitude_trace.csv`, `docs/validation.json`, `docs/attitude_estimate.png`, and `docs/measurement_weight.png`.

## Model and scope

The estimated state is `[roll, pitch, gyro_bias_x, gyro_bias_y, gyro_bias_z]`. It intentionally has no yaw state: absolute yaw is unobservable from a six-axis accelerometer/gyroscope alone without an external heading reference. Roll and pitch are referenced to gravity. See [`docs/spec.md`](docs/spec.md) for the nonlinear transition, measurement model, Jacobians, covariance update, and simulation assumptions. The yaw observability limit is explained in [`docs/references.md`](docs/references.md).

The accelerometer trust scale uses the difference between measured acceleration magnitude and `g`. It helps reject the included vibration scenario but cannot detect direction-preserving linear acceleration that leaves the norm near `g`; the tests pin this limitation. It does not make arbitrary translational acceleration observable or guarantee flight-control performance. All signals are synthetic; there is no real sensor capture, target hardware timing, aircraft validation, or safety qualification.

## Verification

The tests compare analytic state and gravity Jacobians against finite differences, check static tilt and gyro-bias convergence, verify covariance symmetry/positive semidefiniteness, exercise invalid measurements, and compare a seeded noisy/vibrating trajectory against accelerometer-only and gyro-only baselines. `make robustness` runs the 25-second scenario at 50, 100, and 200 Hz for three seeds and writes `docs/robustness.csv`. Exact command evidence and default run metrics are in [`docs/verification.log`](docs/verification.log).

Independent verification remains required; see [`OPUS_REVIEW_REQUIRED.md`](OPUS_REVIEW_REQUIRED.md).
