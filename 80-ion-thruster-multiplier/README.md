# Ion Thruster High-Voltage Grid Supply

## In plain words

**How does a low-voltage spacecraft supply produce a much higher DC voltage?**

1. The simulation starts with a 28 V supply and models an alternating voltage at the transformer output.
2. Diodes steer charge into successive capacitors on alternate portions of the waveform. The stored voltages add across the stages.
3. Compare the alternating input with the rising DC output. The startup delay reflects the time required to charge the stages under load, and the supply current surges while they fill.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#80)** · [View the source data](output/trace.csv)

The indicators compare the secondary's peak voltage and the output voltage on one scale.

[![Ion thruster grid supply · Secondary and Output · Time (s)](../docs/motion/80.gif)](https://shonzinger-spec.github.io/ee-portfolio/#80)

**Reading the results**

Follow the output during startup and compare its rise with the later plateau. The CSV also records the lowest and highest stage voltages, once per switching period. The fast waveforms of the last three periods are in [last_periods.csv](output/last_periods.csv).

## Implementation

**(simulated, open source)** A Python switched simulation of a 28 V bus, transformer-equivalent sine drive, and ten-stage Cockcroft-Walton multiplier supplying an illustrative 1000 V electrostatic grid load.

The model tracks the voltage on all twenty capacitors, the current in all twenty diodes, and the sag of the input bus, 200 times per switching period. Load drop and ripple agree with the published formulas for this circuit, and the energy taken from the supply is fully accounted for. Transformer resonance, switching-device dynamics, parasitics, insulation, arcing, thermal effects, and spacecraft qualification are outside scope. This is not a thruster design or flight-power prediction.

## Simulation output

![Waveforms](output/waveforms.svg)

| Default result | Simulation | Published formula |
|---|---|---|
| Output | 1002 V | |
| Drop caused by the load | 69 V | 71.5 V |
| Ripple, peak to peak | 5.5 V | 5.5 V |
| Peak / steady supply current | 19 A / 2.3 A | |

## Run

```sh
python3 -m ion --output output
python3 -m pytest -q
python3 tools/negative_gate.py
```

See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md). All reported numbers must be read from the generated verification log.
