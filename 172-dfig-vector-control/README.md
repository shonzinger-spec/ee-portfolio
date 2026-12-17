# DFIG stator-flux vector control (Prompt 172)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#172)**

[![Wind generator vector control · Reference and Export · Time (s)](../docs/motion/172.gif)](https://shonzinger-spec.github.io/ee-portfolio/#172)

This Python simulation integrates stator and rotor flux-linkage equations in a synchronous dq frame. It recovers stator/rotor currents through the coupled inductance matrix, calculates a turbine Cp(lambda) power reference, aligns the controller frame to stator flux, and uses separate active/reactive outer loops with a rotor-current inner loop and rotor-voltage limit.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Wind steps, power tracking, rotor current and speed](docs/img/dfig_response.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m dfig --config examples/demo.json --out output/demo
```

## Limits

The model is averaged and synthetic. It omits switching converters, DC-link dynamics, aerodynamic drivetrain modes, unbalanced faults, grid-code functions and measured machine parameters. The demonstration is not a validated wind turbine design or grid-connection assessment.
