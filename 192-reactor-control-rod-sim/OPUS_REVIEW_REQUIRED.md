# Independent Opus review required — Prompt 192

Status: implementation and local verification complete; **not yet independently reviewed**.

Please independently review:

- The six-group point-kinetics equations, delayed-neutron data provenance, critical equilibrium precursor initialization, and use of normalized flux.
- Fuel/coolant thermal-deviation equations, feedback signs and units, target equilibrium calculation, and plant/controller state scaling.
- Discretization of the linearized model, augmented LQI integrator and gain, saturation/anti-windup handling, and response to the target step.
- Radau integration tolerances/step limits and whether the metrics accurately identify settling and actuator constraints.
- Stepper position quantization, rate/travel limits, and all run artifacts/tests.
- Every limitation: no spatial/core-specific model, no detailed thermal hydraulics, no real electromagnetic rod drive, no protection system, and no operational/safety/plant claim.

Do not mark this independent review complete until equations, units, numerical behavior, and limitations have been checked.
