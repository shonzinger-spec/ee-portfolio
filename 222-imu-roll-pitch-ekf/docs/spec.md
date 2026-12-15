# Prompt 8 specification

## Goal
Estimate flight-controller roll and pitch from simulated six-axis MEMS gyro and accelerometer samples with a nonlinear extended Kalman filter. Gyroscope bias is estimated online, and acceleration magnitude departures inflate measurement covariance to reduce trust in dynamic/vibratory accelerometer readings.

## State and observability
The five-element state is `[roll, pitch, gyro_bias_x, gyro_bias_y, gyro_bias_z]`. The quaternion/yaw state is intentionally omitted: a six-axis IMU with no magnetometer or external heading reference cannot observe absolute yaw. Roll and pitch are estimated relative to the gravity vector. The z-axis gyro bias is retained because body-axis rates couple into Euler roll/pitch dynamics away from level.

## Model
Using body rates after bias correction `p, q, r`, the Euler kinematics are:

- `roll_dot = p + q sin(roll) tan(pitch) + r cos(roll) tan(pitch)`
- `pitch_dot = q cos(roll) - r sin(roll)`

The nonlinear state is integrated with midpoint steps no longer than 5 ms; one sensor interval may contain multiple substeps. The discrete state, sampled-gyro input, and bias-walk covariance Jacobians are composed across those steps. The analytic continuous-time Jacobian is evaluated at both the start and midpoint. Each internal step forms the exact local Jacobian of its unprojected midpoint map and sampled-gyro input Jacobian; this avoids using a truncated matrix exponential when Euler rates grow near the pitch singularity. Gyro sample noise and bias random walk (standard deviation in rad/s per sqrt-second) contribute to process covariance. The gravity-vector measurement model is `g_body = [-sin(pitch), sin(roll) cos(pitch), cos(roll) cos(pitch)] * g`; its analytic Jacobian is evaluated at the current estimate. The correction uses a solve for the Kalman gain and a Joseph-form covariance update.

Accelerometer measurement variance scales upward with squared acceleration-magnitude departure from `g`, capped by configuration. This suppresses samples contaminated by vibration or translational acceleration when they change acceleration magnitude. A direction-preserving linear acceleration can keep the measured norm near g and evade this check; the test suite documents this limitation explicitly.

## Validation target
A seeded trajectory includes smooth roll/pitch/yaw motion, fixed gyro bias, gyro white noise, accelerometer noise, and high-frequency acceleration vibration. Validation compares EKF roll/pitch RMSE with raw accelerometer tilt and gyro-only integration. This is a synthetic model, not a flight-control qualification or hardware measurement.
