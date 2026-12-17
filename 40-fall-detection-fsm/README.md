# Synthetic wearable fall-detection FSM

## In plain words

A dropped device can produce a sharper impact than a simulated fall. The classifier therefore looks at the sequence of motion before and after impact, including orientation change and the period of stillness that follows.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#40)** · [View the source code](fall_fsm/detector.py)

[![Fall detection · Acceleration · Time (s)](../docs/motion/40.gif)](https://shonzinger-spec.github.io/ee-portfolio/#40)

**Reading the results**

Compare the fall, near-fall and device-drop scenarios. Pause at the largest acceleration peak, then inspect the next few seconds. The scenario figure below separates the impact time from the later alarm decision.

## Implementation

Python simulation of a low-rate wearable inertial sensor and deterministic finite-state classifier. It tracks acceleration magnitude, absolute jerk, gravity-vector orientation change, impact timing, and a post-impact low-motion window before raising an alarm.

Run:

```sh
python3 -m pytest -q
python3 -m fall_fsm --output results/scenario_summary.json --plot results/scenarios.png
```

All inputs are synthetic. This is an algorithm demonstration, not a medical-grade or emergency-response detector, and its scores do not establish real-world sensitivity or safety. A dropped device can resemble a fall; real validation needs diverse, ethically collected data and human-factors review.

## Simulation output

![Fall detector response across synthetic motion scenarios](results/scenarios.png)
