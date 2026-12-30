# Pacemaker defibrillation-transient protection model

## In plain words

**How much of a simulated electrical surge reaches a sensing input?**

1. The circuit simulation applies a brief surge to a model of a protected input and records voltages at successive stages.
2. A spark gap fires at 650 V and diverts the pulse. A large series resistor then limits the current into two sets of clamps.
3. Compare the source peak with the residual peak at the input. The result describes this circuit model and cannot establish medical device safety.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#36)** · [View the plotting code](scripts/plot_results.py)

[![Defibrillation transient protection · Clamp and Amplifier · Time (s)](../docs/motion/36.gif)](https://shonzinger-spec.github.io/ee-portfolio/#36)

**Reading the results**

The preview compares the clamp and amplifier nodes. The full plot also shows the surge node, where the gap fires within 10 ns, holds an arc for about 12 ms and then goes out.

## Implementation

An ngspice transient teaching model for a high-energy capacitive surge source, voltage-triggered spark-gap/GDT stage, series isolation, and secondary silicon clamps at a simplified sensing-amplifier input. The example source capacitor stores 360 J at its initial condition; the deck records the protected-node response and confirms the energy delivered.

Running the deck with one part removed at a time shows what each stage does:

| Case | Surge node peak | Amplifier peak | Heat in the isolation resistor (20 ms) |
|---|---|---|---|
| As designed, either polarity | 650 V | 6.08 V | 0.0005 J |
| No spark gap | 3998 V | 6.09 V | 3.2 J |
| No first clamps | 650 V | 6.18 V | 0.0005 J |
| No second clamps | 650 V | 6.18 V | 0.0005 J |
| No clamps at all | 650 V | 590 V | under 0.0001 J |

The resistor and clamps set the amplifier voltage. Either clamp pair is enough on its own. The spark gap hardly changes that voltage; it keeps 4 kV off the resistor.

The pulse and protector are idealized abstractions. They do not reproduce a standardized test generator or any specific external defibrillator waveform. IEC 60601-2-4 does not define one universal shock waveshape; see `docs/references.md`. The circuit is not a device design, a compliance test, or evidence of safe pacemaker operation. No hardware guidance should be inferred. Standards-based medical-device protection requires qualified engineering, controlled test equipment, and formal risk management.

Requirements: ngspice 39+, Python 3, NumPy, Matplotlib and pytest. Run `./sim/run_spice.sh`, `python3 sim/cases.py` for the table, `python3 -m pytest -q` and `./tests/negative_gate.sh`. The result is simulated and open source. Read `docs/model.md` and the [review record](OPUS_REVIEW_REQUIRED.md) before interpreting the output.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `sh sim/run_spice.sh && PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Defib protection](docs/img/defib_protection.png)
