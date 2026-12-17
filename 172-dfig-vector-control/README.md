# DFIG stator-flux vector control

## In plain words

**How does a wind generator follow changing wind while controlling power sent to the grid?**

1. A turbine model uses wind and rotor speed to calculate the requested real power.
2. The controller expresses measured electrical quantities in a rotating reference frame. It adjusts rotor currents to influence useful power and reactive power separately.
3. Compare requested and exported power after a wind change. Their separation shows how quickly the electrical control can follow the turbine model.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#172)** · [View the plotting code](scripts/plot_results.py)

Alternating generator sectors track reference and exported power on separate normalized scales.

[![Wind generator vector control · Reference and Export · Time (s)](../docs/motion/172.gif)](https://shonzinger-spec.github.io/ee-portfolio/#172)

**Reading the results**

Compare requested and exported active power immediately after each step. The lower panels show the current commands and rotor voltage needed during the adjustment. Those signals help explain why exported power takes time to follow the reference.

## Implementation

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
