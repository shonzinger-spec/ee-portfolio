# Dual-loop CC-CV battery charger simulation

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#30)**

[![Constant-current and constant-voltage charging · Measured and Reference · Time (h)](../docs/motion/30.gif)](https://shonzinger-spec.github.io/ee-portfolio/#30)

Discrete-time simulation of an averaged charger current stage with a fast inner current PI loop and a slower outer cell-voltage PI loop. It blends CC and CV current commands smoothly near the voltage limit, uses conditional integrator anti-windup, and aligns the voltage-loop integrator for bumpless entry into CV influence.

Run:

```sh
python3 -m pytest -q
python3 -m cccv_charger --output results/charge.csv --plot results/charge.png
```

The plant is a simple single-cell equivalent model for control-law exploration. It is simulated and open source; it is not a safety-certified charger, cell characterization, battery-management system, or hardware design. Never use these gains or results to charge a real cell.

## Simulation output

![Charge current and voltage through the CC and CV stages](results/charge.png)
