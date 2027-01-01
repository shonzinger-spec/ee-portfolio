# RF microstrip and Smith chart tool

## In plain words

**How can a radio deliver more power to a load that differs from its 50-ohm feed line?**

1. The design starts with a complex load impedance at 5.8 GHz and calculates combinations of two reactive components.
2. Each component moves the apparent impedance along a different path on a Smith chart. The matching network aims for the chart center.
3. The center represents a 50-ohm match. Follow the reflection away from the design frequency to see how quickly the match deteriorates.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#28)** · [View the source data](results/match.json)

[![Smith chart matching · Reflection · Frequency (GHz)](../docs/motion/28.gif)](https://shonzinger-spec.github.io/ee-portfolio/#28)

**Reading the results**

Switch between the four networks and compare how fast the reflection rises on each side of 5.8 GHz. All reach zero there, but some stay low over a wider range. The curves assume ideal components.

## Implementation

Python utility for estimating quasi-static microstrip impedance and finding every ideal match with one or two parts that transforms a complex load to 50 ohms at 5.8 GHz. It writes the part values and a frequency sweep to files and draws each impedance path on a Smith chart.

Run from this folder:

```sh
python3 -m pytest -q
bash tests/negative_gate.sh
python3 -m rf_smith --input data/example.json --output results/match.json --plot results/smith.png
```

For the 25+j40 ohm example load there are four matches:

| Parts, starting at the load | Reflection below 0.1 | Worst reflection with parts 5% off |
|---|---|---|
| series C, then shunt C | 5.30 to 6.27 GHz | 0.029 |
| shunt C, then series C | 5.37 to 6.25 GHz | 0.031 |
| shunt C, then series L | 5.39 to 6.15 GHz | 0.069 |
| series C, then shunt L | 5.54 to 6.09 GHz | 0.075 |

The example's microstrip line is 50.3 ohms. The negative gate breaks nineteen rules one at a time and requires a test to fail for each. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log). Parasitics, component Q, self-resonance, board stackup dispersion, finite copper thickness, launch effects, and fabrication tolerance are not modeled. Simulated and open source; validate with a field solver and VNA before fabrication.

## Simulation output

![Impedance transformation on the Smith chart](results/smith.png)
