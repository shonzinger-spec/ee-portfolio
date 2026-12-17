# Synthetic gripper/tissue force-control model

## In plain words

**How can a gripper limit contact force when a soft object suddenly gets stiffer?**

1. A simulated jaw closes against a surface whose stiffness changes during the experiment. A sensor measures the resulting force with filtering and delay.
2. The controller changes jaw motion according to force error. A separate guard can request retraction as force approaches the configured limit.
3. Compare peak force and how long it takes to settle after the change. The delay explains why force may keep rising briefly after the command changes.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#206)** · [View the source code](gripper_impedance.py)

Two sliders indicate contact force under different stiffness changes. Their travel is a force scale.

[![Gripper force control · Soft to medium and Medium to firm · Time (s)](../docs/motion/206.gif)](https://shonzinger-spec.github.io/ee-portfolio/#206)

**Reading the results**

Compare the force peaks as the stiffness changes. The position plot shows when the modeled jaw retracts and how the guard resets. The contact materials and force limits are synthetic examples for studying control behavior.

## Implementation

This project models one jaw closing against a compliant tissue element with a discrete force-admittance controller. It runs soft, medium, and firm stiffness-change scenarios, includes a sensor filter and actuator lag, and applies a hysteretic force guard that retracts the jaw before the configured force limit.

## Simulation output

![Gripper impedance results](outputs/gripper_impedance_results.png)

## Model

The unilateral tissue contact is a Kelvin-Voigt element:

```text
penetration = max(0, jaw_position - contact_position)
F_contact = max(0, stiffness*penetration + damping*max(jaw_velocity, 0))
```

Tissue stiffness transitions smoothly between its start and end values. A first-order sensor model estimates contact force. The controller maps force error to a bounded jaw velocity command, and the jaw velocity follows that command through a first-order actuator response. If filtered force reaches 88% of the configured cap, a latch commands retraction until force falls below 72% of the cap. The default force reference is 3 N and the example cap is 5 N.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 gripper_impedance.py --output-dir outputs
python3 -m pytest -q
```

The CLI writes a JSON summary and a plot to `outputs/`.

## Limits

All tissue stiffness, damping, jaw mass, sensor and actuator parameters are synthetic. The model has one translational degree of freedom and omits tissue viscoelastic memory, geometry, cutting, perfusion, sensing noise, actuator saturation, tool compliance, sterilization, and clinical workflow. It is an educational contact-control simulation only and does not establish clinical safety, device performance, or a safe surgical force. See [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
