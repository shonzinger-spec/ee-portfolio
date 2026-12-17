# Ion Thruster High-Voltage Grid Supply

## In plain words

**How does a low-voltage spacecraft supply produce a much higher DC voltage?**

1. The simulation starts with a 28 V supply and models an alternating voltage at the transformer output.
2. Diodes steer charge into successive capacitors on alternate portions of the waveform. The stored voltages add across the stages.
3. Compare the alternating input with the rising DC output. The startup delay reflects the time required to charge the stages under load.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#80)** · [View the source data](output/trace.csv)

The indicators compare secondary and output voltages on one scale.

[![Ion thruster grid supply · Secondary and Output · Time (s)](../docs/motion/80.gif)](https://shonzinger-spec.github.io/ee-portfolio/#80)

**Reading the results**

Follow the output during startup and compare its rise with the later plateau. The CSV also records the lowest and highest stage voltages. The saved samples are too widely spaced to reconstruct the fast secondary waveform, so use them to inspect the charging trend.

## Implementation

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
