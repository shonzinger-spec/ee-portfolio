# 128 — Reduced HVDC LCC Link Simulator

## In plain words

**How does a high-voltage DC link respond when the AC supply weakens?**

1. The model starts from three AC phase voltages and estimates the voltage available to the converters at each end of the link.
2. It calculates how the difference between the two DC terminal voltages changes line current. A feedback loop adjusts switching timing to track the requested power.
3. Compare moderate and severe disturbances. A controller can change timing quickly while the current and available transfer power still take time to recover.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#128)** · [View the source data](output/)

The line connects two terminals. Both markers display transferred power on a common scale.

[![HVDC converter control · Transferred power · Time (s)](../docs/motion/128.gif)](https://shonzinger-spec.github.io/ee-portfolio/#128)

**Reading the results**

Compare the moderate and severe cases at the start of the disturbance and during recovery. The control plot below shows how changes in converter voltage, current and firing angle combine to produce the transferred-power trace.

## Implementation

A Python teaching model of a two-terminal, 12-pulse line-commutated converter (LCC) HVDC link. It calculates positive-sequence AC voltage from three phase phasors, models average rectifier/inverter DC voltages, simulates link-current dynamics, applies a power-tracking firing-angle PI loop, and emits idealized 12-pulse firing schedules.

> **Educational simulation only.** This average-value model is not a detailed valve/commutation model, equipment design, protection study, control tuning recommendation, or grid interconnection study.

## Simulation output

![Converter control response in the severe disturbance case](output/severe/control_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m hvdc_lcc --scenario examples/phase_imbalance.json --output output
python -m unittest discover -s tests -v
```

The CLI writes a JSON summary, time series CSV, and SVG plots of power tracking and firing angle. See [model notes](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).

## References

- IEEE Std 1204, *Guide for Planning DC Links Terminating at AC Locations Having Low Short-Circuit Capacities*: <https://standards.ieee.org/ieee/1204/10148/>
- CIGRE, *Guide for planning DC links terminating at AC locations having low short-circuit capacities — Part I*: <https://www.e-cigre.org/publications/detail/068-guide-for-planning-dc-links-terminating-at-ac-locations-having-low-short-circuit-capacities-part-1-acdc-interaction-phenomena.html>

The references provide system context; this project does not claim to implement their procedures or validate an HVDC design.
