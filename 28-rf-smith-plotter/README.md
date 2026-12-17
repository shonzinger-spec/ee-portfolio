# RF microstrip and Smith chart tool

## In plain words

This example matches a complex load of 25 + j40 Ω to a 50 Ω source at 5.8 GHz. It computes two possible orders for the series and shunt components and traces how each element moves the impedance across a Smith chart.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#28)** · [View the source data](results/match.json)

[![Smith chart matching · Reflection · Matching step](../docs/motion/28.gif)](https://shonzinger-spec.github.io/ee-portfolio/#28)

**Reading the results**

Switch the network order and compare the intermediate points. Both ideal solutions end at the chart center, where the reflection magnitude reaches zero. That match applies at the design frequency and assumes ideal components.

## Implementation

Python utility for estimating quasi-static microstrip impedance and synthesizing ideal lumped L networks that transform a complex load to 50 ohms at 5.8 GHz. It writes the selected topology and component values to JSON and renders the impedance trajectory on a matplotlib Smith chart.

Run from this folder:

```sh
python3 -m pytest -q
python3 -m rf_smith --input data/example.json --output results/match.json --plot results/smith.png
```

The matching search considers series-first and shunt-first L/C networks. It reports infeasible loads explicitly. For the 25+j40 ohm example load it finds four exact solutions, two of each topology (`docs/verification.log`). The chart uses normalized impedance reflection coefficient; plotted points are ideal circuit calculations. Parasitics, component Q, self-resonance, board stackup dispersion, finite copper thickness, launch effects, and fabrication tolerance are not modeled. Simulated and open source; validate with a field solver and VNA before fabrication.

## Simulation output

![Impedance transformation on the Smith chart](results/smith.png)
