# DFIG stator-flux vector control (Prompt 172)

This Python simulation integrates stator and rotor flux-linkage equations in a synchronous dq frame. It recovers stator/rotor currents through the coupled inductance matrix, calculates a turbine Cp(lambda) power reference, aligns the controller frame to stator flux, and uses separate active/reactive outer loops with a rotor-current inner loop and rotor-voltage limit.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m dfig --config examples/demo.json --out output/demo
```

## Limits

The model is averaged and synthetic. It omits switching converters, DC-link dynamics, aerodynamic drivetrain modes, unbalanced faults, grid-code functions and measured machine parameters. The demonstration is not a validated wind turbine design or grid-connection assessment.
