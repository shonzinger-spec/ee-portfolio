# EV regenerative braking energy estimator

## In plain words

**How much braking energy can an electric vehicle actually recover?**

1. The model replays a recorded speed schedule and calculates how much slowing comes from drag and rolling resistance.
2. It estimates the braking power still required and applies the limits of the regenerative path to find what can flow back to the battery.
3. Add up power over time to compare available braking energy with recovered energy. A short, tall peak can contribute less than a long, gentle stop.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#52)** · [View the source data](output/trace.csv)

Indicators compare braking power and the part recovered by the drivetrain.

[![Regenerative braking · Braking and Regenerated · Time (s)](../docs/motion/52.gif)](https://shonzinger-spec.github.io/ee-portfolio/#52)

**Reading the results**

Find a braking event and compare the two mechanical power traces. Their separation shows the share left to friction. To evaluate recovered battery energy, use the electrical power column and integrate it over the drive cycle.

## Implementation

Prompt 52: a time-domain longitudinal vehicle model that replays the EPA FTP-75 one-hertz speed trace and estimates the energy a regenerative braking controller can return to a battery.

The model includes vehicle inertia, aerodynamic drag, rolling resistance, speed/torque-dependent motor-inverter efficiency, motor torque limits, a battery charge-power limit with high-SOC taper, and regen-first friction brake blending. The bundled drive-cycle file is the published EPA Federal Test Procedure trace. Vehicle and efficiency-map values are configurable demonstration assumptions; they are not measured vehicle data.

## Simulation output

![Regen profile](output/regen_profile.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m evregen --cycle data/ftp75.txt --out output
python3 -m pytest
./tests/negative_gate.sh
```

The run writes `summary.json`, a per-second `trace.csv`, and `regen_profile.png` under the output directory. Values are simulation results, not a range, certification, or production-vehicle claim. Read [model notes](docs/model.md) and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).

## Example result

Regenerated energy, friction-brake energy, and recovery ratio are generated in `docs/verification.log` from the exact command above. They depend on the illustrative vehicle and drive maps and must not be interpreted as observed vehicle performance.
