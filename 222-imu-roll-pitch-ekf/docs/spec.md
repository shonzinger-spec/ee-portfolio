# Specification

## Goal
Estimate roll and pitch from simulated six-axis MEMS gyro and accelerometer samples in any attitude, together with the three gyro biases and an uncertainty.

## State and observability
The filter stores `u`, a unit vector in the body frame that points up, and the gyro bias `b`. Axes: x forward, y to the side, z up when level, so `u = [-sin(pitch), sin(roll) cos(pitch), cos(roll) cos(pitch)]`. No attitude is special for a direction, unlike for roll and pitch angles, which break down when pointing straight up or down.

The error state has six parts: a small rotation `e`, defined by `u_true = R(-e) u`, and the bias error. A rotation about `u` itself is heading. It changes nothing that is measured or reported, so its uncertainty is removed after every step. Bias about the vertical axis shows up only when the device tilts.

## Prediction
For a rate `w = gyro - b` held over a step `dt`, the exact solution is `u' = R(-w dt) u`. The error follows `e' = R(-w dt) e - dt J (bias error)`, where `J` is the average of `R(-s w dt)` for `s` from 0 to 1. Each gyro sample's noise enters through the same `dt J`. Bias drifts as a random walk.

## Correction
The expected accelerometer reading is `g u`, with slope `g [u]x` for the error `e`. The correction uses a linear solve for the gain and the Joseph form for the covariance. The measurement variance is raised in two ways:

1. **Wrong size.** The variance grows with the square of the relative difference between the measured size and `g`, up to 100 times.
2. **Lasting difference.** The difference between measured and expected gravity is averaged over 0.3 s, which removes vibration. The part above 0.1 m/s² plus three times the filter's own tilt uncertainty raises the variance with its square. Trust falls but never reaches zero, so a wrong attitude is always corrected in the end. A threshold that rejects readings completely was tried and could lock the filter onto a wrong answer.

The first reading within 20% of `g` sets the starting tilt.

## Known limit
A constant push and a tilt give the same accelerometer reading. Only the gyro can tell them apart, and only until its own drift builds up. See the 30-second case in [`maneuvers.csv`](maneuvers.csv).

## Validation target
A seeded trajectory includes smooth roll/pitch/yaw motion, fixed gyro bias, gyro white noise, accelerometer noise, and vibration. Its error is compared with accelerometer-only tilt and with gyro-only integration from the true start. Separate maneuvers cover pushes, free fall, a loop, a roll and an upside-down start. This is a synthetic model, not a flight-control qualification or hardware measurement.
