# Prompt 66 — flywheel-supported microgrid recovery

## In plain words

A flywheel can supply energy while an engine starts after the utility supply disappears. This simulation follows the interval from the initial loss through generator synchronization and load transfer, tracking how much energy remains available during the transition.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#66)** · [View the source data](output/transient.csv)

The flywheel rim brightens as grid frequency rises within the recorded range.

[![Flywheel frequency recovery · Frequency · Time (s)](../docs/motion/66.gif)](https://shonzinger-spec.github.io/ee-portfolio/#66)

**Reading the results**

The frequency curve stays close to 60 Hz in this example. Zoom into the dip and compare its timing with the generator and flywheel power columns. Frequency recovery and replenishment of stored energy occur on different timescales.

## Implementation

A fixed-step Python time-domain simulation of an abrupt utility loss, flywheel inverter support, engine crank/run-up, phase/frequency matching, generator breaker closure, and staged generator loading.

## Simulation output

![Bus frequency](output/bus_frequency.svg)

## Run

Requires Python 3.10+ and uses only the standard library.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m microgrid --out output --duration 12 --dt 0.001
```

The run writes the sample trace, summary metrics, and a bus-frequency SVG under `output/`.

## Assumptions

All inputs are illustrative. This is a reduced-order educational transient model; it is not a validated data-center power-system, generator, UPS, protection, or safety study. It omits electromagnetic switching waveforms, AVR/governor details, protection coordination, harmonics, load-step dynamics, and manufacturer flywheel curves. Review `docs/model.md` and `docs/verification.log` before interpreting any numbers.
