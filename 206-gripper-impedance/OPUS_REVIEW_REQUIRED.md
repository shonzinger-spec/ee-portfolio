# Opus review required

**Status: awaiting independent review.** This is an educational one-axis contact simulation, not a medical device or clinical control system.

Please inspect the raw code and rerun `python3 -m pytest -q` and `python3 gripper_impedance.py --output-dir outputs`. In particular, review:

1. Contact-force sign, unilateral contact behavior, stiffness ramp, and sensor/actuator lag.
2. Admittance controller direction and whether the hysteretic guard trips and releases as documented.
3. Actual peak contact force versus the configured limit across each stiffness scenario.
4. Whether the high-frequency force residual is calculated and described accurately.
5. That all tissue/device values are synthetic and no clinical safety or surgical deployment claim is made.

Any changes should include fresh test and CLI evidence. Do not connect this simulation to a clinical tool.
