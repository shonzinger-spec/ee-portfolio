# References

- NXP Semiconductors, [AN3461: Tilt Sensing Using Linear Accelerometers](https://www.nxp.com/docs/en/application-note/AN3461.pdf). Gravity-based acceleration does not determine rotation about the gravity axis, so an additional heading reference is needed for absolute yaw.
- Analog Devices, [The Case of the Misguided Gyro](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-139.html). Background on gyroscope heading drift and external heading correction.

These sources justify the yaw/heading scope. They do not validate this EKF or its synthetic results.
