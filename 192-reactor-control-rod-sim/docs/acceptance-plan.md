# Acceptance checks

- The nominal state is critical and growth rates match the inhour equation for positive and negative reactivity.
- Temperature and feedback terms match hand calculation; the target state is an equilibrium.
- The controller's linear design model matches numerical derivatives of the nonlinear plant.
- The stepper keeps fractions and obeys its rate and travel limits.
- Steps to 0.95, 0.8, 0.6, 0.4 and 0.1 settle without falling more than 0.021 below the target.
- The rod rests at steady power.
- Rows run from zero to the end once, and the summary follows its definitions.
- CSV, JSON, and SVG outputs match the simulation. Invalid settings are refused.
- `tests/negative_gate.sh` breaks seventeen rules one at a time; a test must fail for each.
