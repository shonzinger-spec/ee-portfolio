# Pacemaker defibrillation-transient protection model

## In plain words

**How much of a simulated electrical surge reaches a sensing input?**

1. The circuit simulation applies a brief surge to a model of a protected input and records voltages at successive stages.
2. The first protection stage diverts part of the pulse. Series impedance limits current into a second set of clamps.
3. Compare the source peak with the residual peak at the input. The result describes this circuit model and cannot establish medical device safety.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#36)** · [View the plotting code](scripts/plot_results.py)

[![Defibrillation transient protection · Clamp and Amplifier · Time (s)](../docs/motion/36.gif)](https://shonzinger-spec.github.io/ee-portfolio/#36)

**Reading the results**

The preview compares the clamp and amplifier nodes. The full plot also shows the original surge on its own scale. Read the traces at the same instant to see how the stages share the transient in this teaching model.

## Implementation

An ngspice transient teaching model for a high-energy capacitive surge source, voltage-triggered spark-gap/GDT stage, series isolation, and secondary silicon clamps at a simplified sensing-amplifier input. The example source capacitor stores 360 J at its initial condition; the deck records the protected-node response.

The pulse and protector are idealized abstractions. They do not reproduce a standardized test generator or any specific external defibrillator waveform. IEC 60601-2-4 does not define one universal shock waveshape; see `docs/references.md`. The circuit is not a device design, a compliance test, or evidence of safe pacemaker operation. No hardware guidance should be inferred. Standards-based medical-device protection requires qualified engineering, controlled test equipment, and formal risk management.

Requirements: ngspice 39+. Run `./sim/run_spice.sh` and `./tests/negative_gate.sh`. The result is simulated and open source. Read `docs/model.md` and the Opus checklist before interpreting the output.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `sh sim/run_spice.sh && PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Defib protection](docs/img/defib_protection.png)
