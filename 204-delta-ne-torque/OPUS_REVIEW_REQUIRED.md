# Opus review required

**Status: awaiting independent review.** Results are from a synthetic reduced delta robot model and are not validated machine commands.

Please review the geometry and Newton-Euler calculations, then rerun `python3 -m pytest -q` and `python3 delta_dynamics.py --output-dir outputs`. In particular, check:

1. Leg-plane inverse kinematics, elbow branch selection, platform attachment geometry, and workspace limits.
2. Lower-rod force signs and platform force-balance equation.
3. Upper-arm gravity, rod reaction moment, inertia, and actuator torque sign convention.
4. Joint-rate/acceleration finite-difference accuracy and singularity conditioning.
5. Whether the duration bisection satisfies the torque limit for each payload and both gravity cases.
6. That lower-rod mass is omitted and no real robot, motor sizing, safety, or deployment claim is made.

Any correction should include new portfolio-copy test evidence. Do not use the profiles to command a real robot.
