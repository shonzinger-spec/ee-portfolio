# Project 16 — Volt-VAR controller and OpenDSS feeder (simulated, open source)

## In plain words

**How much can a solar inverter correct local voltage while it is exporting power?**

1. The controller compares the local voltage with a four-point response curve. Inside the central band it requests no correction.
2. Outside that band it asks the inverter to supply or absorb reactive power. The available amount depends on how much real power the inverter already carries.
3. Compare the request with the delivered correction. Near the inverter’s rating, the remaining capacity can be too small to meet the full request.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#16v)** · [View the plotting code](scripts/plot_results.py)

[![Feeder Volt-VAR control · Maximum and Minimum · Time (h)](../docs/motion/16v.gif)](https://shonzinger-spec.github.io/ee-portfolio/#16v)

**Reading the results**

The two curves show the voltage at the far end of the feeder, with and without the controller. The solar systems lift it at midday, when the inverters absorb reactive power. Evening load pulls it down, and they supply reactive power. The plot below adds the reactive power behind each correction. At noon the request is larger than the inverter can deliver.

## Implementation

The Python controller implements a four-point Volt-VAR droop curve with a deadband and enforces the inverter capability circle, (P^2+Q^2\le S^2). The DSS file describes a synthetic 12 km radial feeder with two 2.2 MW PV systems and a substation transformer with a voltage regulator. `run_opendss.py` applies hourly load and solar output, then repeats the power flow until each inverter's reactive power agrees with its own voltage to within 0.5 kvar. Real power has priority, so the inverter only offers the capability that solar output leaves unused.

| 24-hour bus voltage | Minimum | Maximum |
|---|---|---|
| Without Volt-VAR | 0.9380 pu | 1.0601 pu |
| With Volt-VAR | 0.9621 pu | 1.0420 pu |

The loads, solar sizes and line lengths were chosen so the controller has work to do. They do not represent a real feeder, and the values are not a claim of ANSI compliance. The regulator moves its tap during the run, and its history differs slightly between the two cases. The tests compare the two runs hour by hour, check the settled output against the droop curve and check the inverter rating against the power OpenDSS reports. See [`docs/opendss_run.log`](docs/opendss_run.log) for the full table and [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.

Run `python3 run_opendss.py` and `python3 -m pytest -q`.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Volt var 24h](docs/img/volt_var_24h.png)
