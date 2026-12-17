# Ion Thruster High-Voltage Grid Supply (Prompt 80)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#80)**

[![Ion thruster grid supply · Secondary and Output · Time (s)](../docs/motion/80.gif)](https://shonzinger-spec.github.io/ee-portfolio/#80)

**(simulated, open source)** A Python reduced-order time-domain demonstration of a 28 V bus, resonant-transformer-equivalent drive, and ten-stage Cockcroft-Walton multiplier supplying an illustrative 1000 V electrostatic grid load.

The state model tracks each stage's capacitor voltage, alternating charge windows, diode-drop-limited charging, stage-dependent load draw, and battery source sag. It writes a trace, summary, and SVG. It is not a full MNA circuit solver: transformer resonance, switching-device dynamics, parasitics, insulation, arcing, thermal effects, and spacecraft qualification are outside scope. This is not a thruster design or flight-power prediction.

## Simulation output

![Waveforms](output/waveforms.svg)

## Run

```sh
python3 -m ion --output output
python3 -m pytest -q
```

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md). All reported numbers must be read from the generated verification log.
