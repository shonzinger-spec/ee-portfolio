# EV regenerative braking energy estimator

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#52)**

[![Regenerative braking · Braking and Regenerated · Time (s)](../docs/motion/52.gif)](https://shonzinger-spec.github.io/ee-portfolio/#52)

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
