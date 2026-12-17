# Wheel-slip traction protection simulator (Prompt 162)

## In plain words

A powered wheel can speed up faster than the vehicle when adhesion falls. The simulated controller compares vehicle speed with wheel-rim speed, reduces the torque limit when slip grows and restores torque as the two speeds converge.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#162)** · [View the source data](output/)

Wheel rotation integrates the recorded rim speed with a scaled display radius.

[![Wheel slip protection · Vehicle and Rim · Time (s)](../docs/motion/162.gif)](https://shonzinger-spec.github.io/ee-portfolio/#162)

**Reading the results**

Look for intervals where rim speed rises above vehicle speed. Compare the fixed-torque and limited cases in the project results to see how the controller trades acceleration against slip as the surface changes.

## Implementation

This simulated, open source educational project couples a single driven wheelset to a vehicle mass through a nonlinear adhesion-versus-slip curve. A sampled controller uses quantized and filtered vehicle/wheel speed to reduce a traction torque cap when slip rises, then restores it with hysteresis. The example compares fixed torque with the limiter across dry, wet, leaf-contaminated, and icy intervals.

## Simulation output

![Slip response](output/demo/slip_response.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m wsp --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

## Limits

Adhesion curves are stylized parameters, not measured rail-condition datasets. This is a single-axle, longitudinal traction model. It does not simulate braking wheel-slide protection, a train consist, lateral dynamics, sanding, adhesion estimation, or a safety-rated embedded controller. Results are not calibrated performance or rail-safety evidence. Model equations and parameter limits are in [`docs/model.md`](docs/model.md).
