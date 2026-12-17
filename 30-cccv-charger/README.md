# Dual-loop CC-CV battery charger simulation

## In plain words

The charging model starts by regulating current. As cell voltage approaches its limit, the voltage controller gradually takes over and reduces the requested current. The design challenge is to make that handoff without creating a jump in the command.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#30)** · [View the source code](cccv_charger/__main__.py)

Measured and reference charging currents set the two fill levels.

[![Constant-current and constant-voltage charging · Measured and Reference · Time (h)](../docs/motion/30.gif)](https://shonzinger-spec.github.io/ee-portfolio/#30)

**Reading the results**

Compare the current request with the simulated measurement as the curves leave the 1 A plateau. The charge plot below adds the cell voltage and the blend between control modes, which explains why the current tapers.

## Implementation

Discrete-time simulation of an averaged charger current stage with a fast inner current PI loop and a slower outer cell-voltage PI loop. It blends CC and CV current commands smoothly near the voltage limit, uses conditional integrator anti-windup, and aligns the voltage-loop integrator for bumpless entry into CV influence.

Run:

```sh
python3 -m pytest -q
python3 -m cccv_charger --output results/charge.csv --plot results/charge.png
```

The plant is a simple single-cell equivalent model for control-law exploration. It is simulated and open source; it is not a safety-certified charger, cell characterization, battery-management system, or hardware design. Never use these gains or results to charge a real cell.

## Simulation output

![Charge current and voltage through the CC and CV stages](results/charge.png)
