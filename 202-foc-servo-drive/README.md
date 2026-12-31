# Cascaded PMSM FOC servo simulation

## In plain words

**Why can a servo miss the same position by a small amount on every revolution?**

1. The simulation turns a motor once with different payloads and includes a magnetic disturbance that repeats with shaft position.
2. An outer loop requests motion corrections and faster current loops produce torque. A lookup table, slightly misaligned as a real one would be, adds compensation based on the current angle.
3. Compare the error with the table on and off over one full turn. Repeating error that remains after compensation points to other limits in the model.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#202)** · [View the source code](foc_servo.py)

The two carriages magnify uncompensated and compensated position errors on a common scale.

[![Field-oriented servo control · Uncompensated and Compensated · Time (s)](../docs/motion/202.gif)](https://shonzinger-spec.github.io/ee-portfolio/#202)

**Reading the results**

Compare the light-payload error curves with compensation disabled and enabled. The detailed results repeat the comparison under a heavier load. Separating those runs makes it easier to distinguish a periodic disturbance from slower tracking caused by inertia.

## Implementation

This Python simulation demonstrates a cascaded position and d-q current controller for a synthetic permanent-magnet synchronous motor (PMSM). It compares light and heavy payload inertias, then repeats each case with a periodic cogging torque lookup table enabled and disabled.

## Simulation output

![Foc servo results](outputs/foc_servo_results.png)

## Model and control structure

The electrical state equations are integrated at a fixed 10 kHz sample rate:

```text
omega_e = pole_pairs * omega_m
Ld * d(id)/dt = vd - R*id + omega_e*Lq*iq
Lq * d(iq)/dt = vq - R*iq - omega_e*(Ld*id + psi_f)
Te = 3/2 * pole_pairs * [psi_f*iq + (Ld-Lq)*id*iq]
J * d(omega_m)/dt = Te - T_cog(theta) - B*omega_m
```

A 1 kHz outer position loop uses position, velocity and integral feedback plus trajectory acceleration and friction feed-forward to request torque. The integral removes the error left by a steady load and is held while a limit is reached. The request plus the table torque is converted to `iq*` and clamped to the current limit, with `id*=0`. The 10 kHz PI current loops add d-q decoupling/back-EMF terms, limit the voltage vector to the configured modulation envelope, and use back-calculation anti-windup. Mechanical speed is advanced semi-implicitly after the electrical state update.

The synthetic cogging disturbance is a sum of configured position harmonics. A 256-bin table stores the modeled torque with a 1 degree angle error and a 5% size error. Periodic linear interpolation provides feed-forward, looked up ahead by the current loop's delay. The two payload inertia cases are 0.0008 and 0.0030 kg·m²; these are assumed examples, not measured actuator values.

The reported position error in micrometres is calculated as angular error times an assumed 5 mm/revolution screw pitch. It is a model-coordinate conversion, not a claim of real machine accuracy.

## Results over one full turn

| Case | Light payload | Heavy payload |
|---|---|---|
| RMS error while moving, no table | 1.05 µm | 1.20 µm |
| RMS error while moving, with table | 0.72 µm | 0.85 µm |

| Table angle error (light payload) | Change in moving error |
|---|---|
| perfect table | 94% smaller |
| 1° and 5% size error | 31% smaller |
| 2° and 5% | 23% larger |
| 5° and 5% | 72% larger |

One disturbance cycle is only 15 degrees long, so a small misalignment matters.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 foc_servo.py --output-dir outputs
python3 -m pytest -q
bash tests/negative_gate.sh
```

The CLI writes `foc_servo_report.json`, `foc_servo_traces.csv`, and `foc_servo_results.png`. The JSON includes per-scenario current/voltage metrics and compensation comparisons.

## Limits

All motor, controller, inertia, cogging, and screw-pitch values are synthetic. This model omits inverter switching, saturation, flux weakening, temperature, sensor quantization, mechanical backlash/compliance, friction nonlinearities, trajectory planning constraints, hardware timing, and measured actuator data. It does not establish micron-scale machine precision, production tuning, hardware safety, or real-time performance. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
