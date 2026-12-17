# Prompt 66 — flywheel-supported microgrid recovery

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#66)**

[![Flywheel frequency recovery · Frequency · Time (s)](../docs/motion/66.gif)](https://shonzinger-spec.github.io/ee-portfolio/#66)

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
