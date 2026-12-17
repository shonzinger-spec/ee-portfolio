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

A parameterized behavioral subcircuit for exploring a precision, low-noise op-amp in ngspice. It includes finite open-loop gain with two poles, input offset, bias currents, a frequency-dependent common-mode path, resistor-derived input voltage noise, finite output resistance, rail headroom, and output-current limiting. This is a generic simulation model, not a model of a particular component.

## Simulation output

**Recreate the plot** · With ngspice, NumPy and Matplotlib installed, run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Opamp results](docs/img/opamp_results.png)

## Run

Requirements: ngspice 39+ and Python 3.10+. From this folder:

```sh
python3 -m pytest -q
./tests/negative_gate.sh
```

The tests run AC/noise and transient decks in `tests/decks/`. `ngspice -b tests/decks/ac_noise.cir` prints AC samples and integrated output noise. The transient decks check output swing and current limit. `tests/negative_gate.sh` removes the behavioral current clamp in an isolated temporary copy and confirms that the same overload exceeds the acceptance limit.

## Model parameters

Edit the `.subckt` parameter defaults in `opamp_model/generic_opamp.sub`: `A0`, `FP1`, `FP2`, `FCMRR`, `CMRR`, `VOS`, `IBIAS`, `EN`, `TNOISE`, `ROUT`, `IMAX`, and `VHEAD`. `EN` is in V/√Hz; the model derives the equivalent series resistance from Boltzmann's constant and `TNOISE`. Model assumptions and the verification boundary are in `docs/model_notes.md`.

This project is simulated and open source. It makes no hardware accuracy, component-selection, or compliance claim. Review the model against the intended SPICE dialect and a vendor model before using it for design decisions.
