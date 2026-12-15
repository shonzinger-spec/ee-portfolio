# Prompt 92 specification

Implement a Python trajectory calculator for robotic joints using the jerk-bounded seven-segment S-curve. For each joint, accept its start and target position plus maximum velocity, acceleration, and absolute jerk. Produce a profile that reaches the target from rest and returns to rest, stays within those limits, and can synchronize multiple independently planned joints to a common finish time. Emit sampled states and a reviewable summary.

Input validation rejects non-finite values, non-positive limits, empty/duplicate names, malformed JSON, invalid sample periods, and out-of-range sampling times. The sample output includes time, position, velocity, acceleration, and jerk for every joint. Output files include CSV, JSON, and a PNG plot.

Scope is an educational kinematic simulator. Nonzero boundary velocity/acceleration, torque/current, gravity, collision constraints, coupled manipulator dynamics, real-time replanning, and safety-rated behavior are excluded and documented.
