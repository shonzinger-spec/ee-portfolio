# Delayed bilateral haptic link

## In plain words

**Why can a remote joystick vibrate when its operator touches a virtual wall?**

1. The model sends motion to a remote actuator and returns the force from a simulated wall. Network delay shifts that force relative to the operator’s motion.
2. One run returns the force directly. Another encodes force and velocity together as traveling waves before sending them through the delay.
3. Compare oscillations and stored energy in both runs. The plots show the tradeoff between a stable interaction and how closely the remote end follows the joystick.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#208)** · [View the source code](main.py)

Master and slave positions share the same travel scale. Watch for lag when motion reverses.

[![Haptic link delay · Master and Slave · Time (s)](../docs/motion/208.gif)](https://shonzinger-spec.github.io/ee-portfolio/#208)

**Reading the results**

Look at how the remote position follows the joystick near contact. Then compare the force and energy plots. A position trace alone can hide energy stored in the communication channel during the delay.

## Implementation

Educational 1-DOF simulation of a master joystick and a remote slave contacting a compliant virtual wall. It compares direct delayed force reflection with a scattering (wave-variable) communication channel and records mechanical and channel energy.

## Simulation output

![Response](artifacts/response.svg)

## Run

```sh
python -m pip install -r requirements.txt
python -m pytest
python main.py --output-dir artifacts
```

The CLI writes a CSV trace, JSON summary, and SVG figure. Use `--duration`, `--dt`, and `--output-dir` to change the run. NumPy and Matplotlib are required for simulation/plots.

## Model and sign convention

The channel wave impedance is `b > 0`. At the master port, positive flow is the master velocity `v_m`. At the slave port, positive channel flow is `-v_s`, so the two channel ends face one another. `F_m` and `F_s` are forces exerted by the channel on each device in each device's positive coordinate. With incoming wave `a` and outgoing wave `c`,

```text
master: a_m = (F_m + b v_m)/sqrt(2b),  c_m = (F_m - b v_m)/sqrt(2b)
slave:  a_s = (-F_s - b v_s)/sqrt(2b), c_s = (-F_s + b v_s)/sqrt(2b)
```

Equivalently, the forces used by the simulator are `F_m = sqrt(2b) a_m - b v_m` and `F_s = -sqrt(2b) a_s - b v_s`; emitted waves are `c_m = a_m - sqrt(2b) v_m` and `c_s = a_s + sqrt(2b) v_s`. Each port obeys the power identity `F_device v_device = (a² - c²)/2`. The channel sends `c_m` to the slave and `c_s` to the master through independent FIFO delay lines. A FIFO sample carries energy `dt*c²/2`; unreceived samples are counted as channel-stored energy.

The master and slave are point masses with viscous damping. A finite-stiffness, damped wall acts only on the slave when it passes the contact plane. A bounded sinusoidal hand force excites the master. The simulation uses explicit force evaluation and semi-implicit Euler integration. In wave mode the CLI rejects one-way delays below 10 ms: shorter-delay experiments showed numerical growth in this explicit sampled model. Positive delays are rounded to an integer number of steps, and the summary reports the effective delay. The direct comparator accepts shorter delays.

The direct-force comparator transmits contact force and position over FIFO delays without wave variables. It is included to show the response of this particular non-passive-by-construction coupling; it is not expected to become unstable in every parameter set. The wave energy ledger does not apply to this comparator and is marked unavailable in its JSON summary.

## Interpretation limits

Scattering variables make an ideal continuous-time communication channel passive for positive `b`; they do not guarantee stability for arbitrary active devices, discretizations, saturation, quantization, or unmodeled dynamics. Delays preserve passivity through stored wave energy but impair transparency and can introduce lag. This code demonstrates only the stated finite-dimensional synthetic model and tested cases. It is not a physical joystick, industrial teleoperation controller, safety assessment, or proof of universal instability elimination or transparent force rendering.

See `docs/verification.log` for the run evidence and `OPUS_REVIEW_REQUIRED.md` for independent review questions.
