# Opus review required

**Status: awaiting independent review.** The model, outputs, and tests are a synthetic simulation and do not establish real servo performance.

Please inspect the source and rerun `python3 -m pytest -q` and `python3 foc_servo.py --output-dir outputs`. In particular, check:

1. PMSM d-q voltage, torque, mechanical, and controller sign conventions.
2. Discrete-time integration stability at the declared sample rates.
3. Current/voltage saturation and anti-windup behavior under constrained scenarios.
4. Periodic lookup interpolation and feed-forward sign through angle wrap.
5. Whether the heavy/light inertia comparison and all generated metrics are interpreted correctly.
6. That the micrometre figure is only a screw-pitch coordinate conversion and is not presented as measured machine precision.
7. That no hardware, timing, safety, production-tuning, or field-performance claim is made.

Any fixes should include fresh portfolio-copy test and CLI output evidence. Do not deploy the example to control machinery.
