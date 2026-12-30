# Dual-loop CC-CV battery charger simulation

## In plain words

**Why does battery charging slow down near the voltage limit?**

1. The charger first requests a steady current. A faster feedback loop corrects the difference between requested and measured current.
2. When cell voltage reaches its limit, a second loop reduces the current request to hold the voltage there. Charging stops once the current is low.
3. Compare requested and measured current during the transition. A deliberate taper appears in both, while a tracking error opens a gap between them.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#30)** · [View the source code](cccv_charger/__main__.py)

Measured and reference charging currents set the two fill levels.

[![Constant-current and constant-voltage charging · Measured and Reference · Time (h)](../docs/motion/30.gif)](https://shonzinger-spec.github.io/ee-portfolio/#30)

**Reading the results**

Compare the current request with the simulated measurement as the curves leave the 1 A plateau. The charge plot below adds the cell voltage and state of charge. Dotted lines mark the change to constant voltage at 1.5 hours and the end of charge at 1.7 hours.

## Implementation

Discrete-time simulation of an averaged charger current stage with a fast inner current PI loop and a slower outer cell-voltage PI loop. The lower of the constant-current and voltage-loop requests is in control, so the change between them has no step. Both loops limit their integrators. The charge ends when current stays below 0.1 A for 30 seconds, and stops with a latched fault if the cell exceeds the setting by 50 mV.

Settings that this controller cannot handle are refused: a voltage above the cell's maximum, a time step too long for the current loop, and a voltage gain too high for the cell's resistance.

Run:

```sh
python3 -m pytest -q
./tests/negative_gate.sh
python3 -m cccv_charger --config data/example_config.json --output results/charge.csv --plot results/charge.png
```

The plant is a simple single-cell equivalent model for control-law exploration. It is simulated and open source; it is not a safety-certified charger, cell characterization, battery-management system, or hardware design. Never use these gains or results to charge a real cell.

## Simulation output

![Charge current and voltage through the CC and CV stages](results/charge.png)
