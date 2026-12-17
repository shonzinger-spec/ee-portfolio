# Synthetic wearable fall-detection FSM

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#40)**

[![Fall detection · Acceleration · Time (s)](../docs/motion/40.gif)](https://shonzinger-spec.github.io/ee-portfolio/#40)

Python simulation of a low-rate wearable inertial sensor and deterministic finite-state classifier. It tracks acceleration magnitude, absolute jerk, gravity-vector orientation change, impact timing, and a post-impact low-motion window before raising an alarm.

Run:

```sh
python3 -m pytest -q
python3 -m fall_fsm --output results/scenario_summary.json --plot results/scenarios.png
```

All inputs are synthetic. This is an algorithm demonstration, not a medical-grade or emergency-response detector, and its scores do not establish real-world sensitivity or safety. A dropped device can resemble a fall; real validation needs diverse, ethically collected data and human-factors review.

## Simulation output

![Fall detector response across synthetic motion scenarios](results/scenarios.png)
