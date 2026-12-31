# 66 — flywheel-supported microgrid recovery

## In plain words

**Can a spinning flywheel keep a microgrid running while the backup engine starts?**

1. The utility supply disappears while the simulated load continues drawing power. The initial shortage pulls grid frequency down.
2. The flywheel releases stored rotational energy through an inverter while the engine starts and ramps up.
3. Compare the lowest frequency with the remaining flywheel energy when the engine takes over. Both determine whether the modeled gap can be covered. Spare engine power then recharges the flywheel.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#66)** · [View the source data](output/transient.csv)

The flywheel rim brightens as grid frequency rises within the recorded range.

[![Flywheel frequency recovery · Frequency · Time (s)](../docs/motion/66.gif)](https://shonzinger-spec.github.io/ee-portfolio/#66)

**Reading the results**

The frequency curve stays close to 60 Hz in this example. Zoom into the dip and compare its timing with the generator and flywheel power columns. Frequency recovers within about two seconds; refilling the flywheel takes about 25. The small rise after five seconds comes from the engine taking over faster than the flywheel lets go.

## Implementation

A fixed-step Python time-domain simulation of an abrupt utility loss, flywheel inverter support, engine crank/run-up, phase/frequency matching, generator breaker closure, engine loading, and flywheel recharging. If the flywheel runs out before an engine connects, protection trips the bus.

## Simulation output

![Bus frequency](output/bus_frequency.svg)

## Run

Requires Python 3.10+ and uses only the standard library.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m microgrid --out output --duration 40 --dt 0.001
```

The run writes the sample trace, summary metrics, and a bus-frequency SVG under `output/`.

## Assumptions

All inputs are illustrative. This is a reduced-order educational transient model; it is not a validated data-center power-system, generator, UPS, protection, or safety study. It omits electromagnetic switching waveforms, AVR/governor details, protection coordination, harmonics, load-step dynamics, and manufacturer flywheel curves. See the [model](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log) before interpreting any numbers.
