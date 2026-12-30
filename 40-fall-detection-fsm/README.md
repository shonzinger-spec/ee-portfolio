# Synthetic wearable fall-detection FSM

## In plain words

**How can a wearable distinguish a fall from a sudden but harmless movement?**

1. The model generates accelerometer readings for falls and similar motions. It tracks acceleration, how quickly it changes and the direction of gravity.
2. A sequence of states checks whether the expected events occur in order and within time limits: an impact within one second, then stillness within twenty.
3. Compare a fall with a near fall. Both contain a large acceleration peak, but after the near fall the wearer is close to upright again.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#40)** · [View the source code](fall_fsm/detector.py)

[![Fall detection · Acceleration · Time (s)](../docs/motion/40.gif)](https://shonzinger-spec.github.io/ee-portfolio/#40)

**Reading the results**

Compare the fall, near-fall and device-drop scenarios. Pause at the largest acceleration peak, then inspect the next few seconds. The scenario figure below separates the impact time from the later alarm decision.

## Implementation

Python simulation of a low-rate wearable inertial sensor and deterministic finite-state classifier. It tracks acceleration magnitude, absolute jerk, gravity-vector orientation change, impact timing, and a post-impact low-motion window before raising an alarm. If the wearer is upright again for three seconds, or the time limits pass, it returns to monitoring. A near fall followed later by lying down to rest therefore does not alarm. Single missing readings are tolerated, and a lost sensor is reported.

Run:

```sh
python3 -m pytest -q
./tests/negative_gate.sh
python3 -m fall_fsm --output results/scenario_summary.json --plot results/scenarios.png
```

All inputs are synthetic. This is an algorithm demonstration, not a medical-grade or emergency-response detector, and its scores do not establish real-world sensitivity or safety. A dropped device can resemble a fall; real validation needs diverse, ethically collected data and human-factors review.

## Simulation output

![Fall detector response across synthetic motion scenarios](results/scenarios.png)
