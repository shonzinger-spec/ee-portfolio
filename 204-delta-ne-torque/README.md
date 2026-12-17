# Delta robot Newton-Euler torque study

## In plain words

**Which motor works hardest when a delta robot picks up a load?**

1. The planner defines the platform’s path. Geometry converts each point into angles for the three arms, then calculates how quickly those angles change.
2. The model balances payload weight and acceleration against forces in the rods. Each force acts through a changing lever arm to produce motor torque.
3. Compare peak torque for the same move with a heavier payload or a tilted gravity direction. The three motors need not share the load equally.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#204)** · [View the source data](outputs/delta_torque_profiles.csv)

Each elbow follows its recorded angle. The rods meet the platform at its simulated Cartesian position.

[![Delta robot torque · Joint 1 and Joint 2 · Time (s)](../docs/motion/204.gif)](https://shonzinger-spec.github.io/ee-portfolio/#204)

**Reading the results**

Switch between payload cases while keeping the gravity orientation fixed. Then hold the mass constant and compare the tilted case. The joint peaks show when each motor is most heavily loaded during the simulated pick.

## Implementation

This Python project models a synthetic three-leg delta robot picking a payload along a smooth Cartesian path. It solves inverse kinematics, derives joint rates/accelerations, solves the moving-platform force balance, calculates upper-arm actuator torques, and selects the shortest move duration meeting a declared motor torque limit under two gravity orientations.

## Simulation output

![Delta torque results](outputs/delta_torque_results.png)

## Model

For each leg, inverse kinematics solves the intersection of the upper-arm circle and lower-rod sphere. The moving platform's translational Newton-Euler balance is

```text
F_platform = (m_platform + m_payload) * (a_platform - g)
U * lambda = -F_platform
```

where each column of `U` is one unit lower-rod vector and `lambda` is the axial rod reaction. Each upper arm is treated as a rigid uniform rod rotating about its base joint. Its scalar Newton-Euler moment equation is

```text
tau_motor + tau_rod + tau_gravity = I_upper_arm * q_ddot
tau_motor = I_upper_arm*q_ddot - tau_rod - tau_gravity
```

Cartesian acceleration comes from the smooth time-scaled path, and joint angular acceleration is obtained from the inverse-kinematic trajectory. This captures path acceleration, changing lever geometry, gravity moments, and upper-arm rotational inertia. The duration optimizer uses bisection over a 0.18–1.50 s search interval to find the shortest move below the assumed 8 N·m per-joint limit for both level and tilted gravity cases. When the minimum search duration already meets the limit, the result is only known to be feasible at 0.18 s; the search does not claim an unconstrained global time optimum below that bound.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 delta_dynamics.py --output-dir outputs
python3 -m pytest -q
```

The CLI generates `delta_torque_report.json`, `delta_torque_profiles.csv`, and `delta_torque_results.png`.

## Limits

Geometry, payloads, masses, and torque limits are synthetic. Lower rods are modeled as massless axial force members; their distributed mass, bending, joint friction, actuator dynamics, collision/contact, motor electrical behavior, and structural vibration are omitted. The platform is orientation-constrained. The reported torques are a simplified feed-forward estimate, not a motor selection, machine recommendation, or validated production profile. Do not use them to command equipment. See [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md) for the independent review checklist.
