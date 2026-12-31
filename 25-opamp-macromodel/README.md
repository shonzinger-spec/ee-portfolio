# Generic precision op-amp SPICE macro-model

## In plain words

**When does a real amplifier stop behaving like an ideal gain block?**

1. The circuit model gives the amplifier limited gain and bandwidth, along with small input errors and noise.
2. Separate simulations vary the input frequency and operating conditions so each limitation can be examined on its own.
3. A gain drop at high frequency points to bandwidth. An output shift with a steady input points to a different source of error, such as offset or bias current.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#25)** · [View the plotting code](scripts/plot_results.py)

[![Op-amp frequency and current limits · Input and Output · Time (ms)](../docs/motion/25.gif)](https://shonzinger-spec.github.io/ee-portfolio/#25)

**Reading the results**

The current-limit test applies a 10 V input pulse. The modeled output reaches only about 0.25 V under that test load. Compare the load-current trace below with the frequency response to distinguish clipping from bandwidth loss.

## Implementation

A parameterized behavioral subcircuit for exploring a precision, low-noise op-amp in ngspice. It includes finite open-loop gain with two poles, input offset, bias currents, common-mode rejection that falls with frequency, resistor-derived input voltage noise, a slew-rate limit, finite output resistance, rail headroom, output-current limiting, and supply currents. This is a generic simulation model, not a model of a particular component.

## Simulation output

**Recreate the plot** · With ngspice, NumPy and Matplotlib installed, run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Opamp results](docs/img/opamp_results.png)

## Run

Requirements: ngspice 39+ and Python 3.10+. From this folder:

```sh
python3 -m pytest -q
./tests/negative_gate.sh
```

The tests measure each effect in ngspice: gain and both poles, common-mode rejection, offset, bias currents, noise, swing, current limit, supply currents, slew rate, overshoot and overload recovery. They are skipped if ngspice is missing. `tests/negative_gate.sh` breaks nineteen parts of the model one at a time and requires a test to fail for each.

| Default model as a follower | Result |
|---|---|
| Bandwidth (-3 dB) | 1.28 MHz, with a 1.17 peak |
| Output noise density | 5 nV/√Hz |
| Output noise, 10 Hz to 1 MHz | 5.4 µV |
| Slew rate | 1 V/µs |
| Recovery from a 20 V overload | about 13 µs |

## Model parameters

Edit the `.subckt` parameter defaults in `opamp_model/generic_opamp.sub`: `A0`, `FP1`, `FP2`, `FCMRR`, `CMRR`, `VOS`, `IBIAS`, `EN`, `TNOISE`, `ROUT`, `IMAX`, `VHEAD`, `SR`, and `IQ`. `EN` is in V/√Hz; the model derives the equivalent series resistance from Boltzmann's constant and `TNOISE`. `TNOISE` must match the simulation temperature. Model assumptions are in `docs/model_notes.md`. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

This project is simulated and open source. It makes no hardware accuracy, component-selection, or compliance claim. Review the model against the intended SPICE dialect and a vendor model before using it for design decisions.
