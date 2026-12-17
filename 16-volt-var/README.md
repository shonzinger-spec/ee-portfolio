# Project 16 — Volt-VAR controller and OpenDSS feeder (simulated, open source)

## In plain words

**How much can a solar inverter correct local voltage while it is exporting power?**

1. The controller compares the local voltage with a four-point response curve. Inside the central band it requests no correction.
2. Outside that band it asks the inverter to supply or absorb reactive power. The available amount depends on how much real power the inverter already carries.
3. Compare the request with the delivered correction. Near the inverter’s rating, the remaining capacity can be too small to meet the full request.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#16v)** · [View the plotting code](scripts/plot_results.py)

[![Feeder Volt-VAR control · Maximum and Minimum · Time (h)](../docs/motion/16v.gif)](https://shonzinger-spec.github.io/ee-portfolio/#16v)

**Reading the results**

The two curves bound the bus voltages at each hour. Their separation shows how much voltage varies across the feeder at that moment. The plot below pairs those daily extremes with the controller’s response curve.

## Implementation

The Python controller implements a four-point Volt-VAR droop curve with a deadband and enforces the inverter capability circle, (P^2+Q^2\le S^2). The accompanying DSS file describes a small radial feeder with two PV systems and a substation transformer/regulator. `run_opendss.py` applies hourly solar output, solves the feeder, reads bus voltages, and sets PV reactive power from the controller.

OpenDSSDirect 0.9.4 executed the 24-hour control run successfully. The model produced bus voltages from 0.9785 to 1.0028 pu in this particular feeder/profile setup. These values are simulation outputs only, not a claim of ANSI compliance or real feeder performance. The controller and feeder integration tests pass; see `docs/opendss_run.log` for the command and output.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Volt var 24h](docs/img/volt_var_24h.png)
