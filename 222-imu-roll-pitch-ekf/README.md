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

Compare estimated roll with the known simulated angle, then inspect the pitch and measurement-weight plots. The robustness table repeats the experiment with different sample rates and noise realizations, and the maneuver table shows harder cases, including one where the filter fails. Gravity provides a reference for tilt but cannot establish heading by itself.

## Implementation

This project simulates a flight-controller six-axis MEMS IMU and estimates gravity-referenced roll and pitch with an Extended Kalman Filter. It stores which way is up as a direction rather than as two angles, so loops, rolls and upside-down starts work. It also estimates three gyro biases. It trusts the accelerometer less when the measured acceleration has the wrong size, or when it differs from expected gravity for longer than vibration would.

| Smooth 60-second example | RMS tilt error |
|---|---|
| Filter | 0.074° |
| Accelerometer only | 2.8° |
| Gyro only | 7.3° |

| Harder cases, worst of three runs | Largest error | Largest claimed uncertainty |
|---|---|---|
| Full loop | 0.55° | 0.21° |
| Full roll | 0.48° | 0.26° |
| Starts upside down | 0.44° | 0.16° |
| Free fall, 3 s | 0.67° | 0.27° |
| 1 g forward, 5 s | 0.60° | 0.36° |
| 0.3 g sideways, 5 s | 0.89° | 0.35° |
| 0.3 g sideways, 15 s | 2.1° | 0.90° |
| 0.05 g sideways, 5 s | 2.6° | 0.23° |
| **0.3 g sideways, 30 s** | **19°** | **1.9°** |

The first second of each run is left out. The last row is a real limit: a push that lasts long enough cannot be told from a tilt.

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

The estimated state is the up direction and three gyro biases. Roll and pitch are computed from it for display. It intentionally has no yaw state: absolute yaw is unobservable from a six-axis accelerometer/gyroscope alone without an external heading reference. Roll and pitch are referenced to gravity. See [`docs/spec.md`](docs/spec.md) for the nonlinear transition, measurement model, Jacobians, covariance update, and simulation assumptions. The yaw observability limit is explained in [`docs/references.md`](docs/references.md).

Lowering trust during a push limits the error but does not remove it, and the claimed uncertainty is too small while the push lasts. All signals are synthetic; there is no real sensor capture, target hardware timing, aircraft validation, or safety qualification.

## Verification

The tests compare the filter's slopes with finite differences, its uncertainty with hand formulas, and its turns with the exact rotation. They check still, moving, upside-down, looping, falling and pushed cases, and pin the long-push limit. `make robustness` runs the 25-second scenario at 50, 100, and 200 Hz for three seeds and writes `docs/robustness.csv` and `docs/maneuvers.csv`. `bash tests/negative_gate.sh` breaks twenty-two rules one at a time and requires a test to fail for each.

See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
