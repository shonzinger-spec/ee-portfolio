# Prompt 8 acceptance checklist

- [x] Run a nonlinear 5-state roll/pitch and 3-axis gyro-bias EKF driven by six-axis samples.
- [x] Evaluate analytic continuous and composed discrete Jacobians dynamically; compare against finite differences, including a near-singularity 88° case.
- [x] Propagate process covariance and apply accelerometer correction with a linear solve and Joseph-form covariance update.
- [x] Validate static tilt and x/y gyro-bias convergence, moving-case x/y/z bias errors, and covariance symmetry/PSD.
- [x] Exercise zero/malformed sensor data, invalid time steps/settings, variance-scale cap, exact pitch-bound covariance retention, and transactional crossing rejection for gyro and accelerometer updates.
- [x] Pin the known norm-preserving acceleration limitation so the magnitude gate is not overstated.
- [x] Compare default seeded 60 s replay against accel-only and gyro-only baselines; compare the near-singularity 0.1 s state step against 10 µs RK4.
- [x] Repeat 25 s vibration/bias cases over three seeds and 50/100/200 Hz; all EKF cases must beat both baselines.
- [x] Generate trace CSV, metrics JSON, attitude comparison plot, measurement-weight plot, and robustness CSV.
- [x] Document synthetic-only evidence, yaw unobservability, and aircraft/hardware limitations.
- [x] Prepare an explicit Opus checklist; independent Opus review remains pending.
