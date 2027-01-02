# 128 — Reduced HVDC LCC Link Simulator

## In plain words

**How does a high-voltage DC link respond when the AC supply weakens?**

1. The model starts from three AC phase voltages and estimates the voltage available to the converters at each end of the link.
2. It calculates how the difference between the two DC terminal voltages changes line current. The sending end adjusts its switching timing to carry the requested power. If it runs out of voltage, the receiving end takes over the current.
3. Compare moderate and severe disturbances. A controller can change timing quickly while the current and available transfer power still take time to recover.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#128)** · [View the source data](output/)

The line connects two terminals. Both markers display transferred power on a common scale.

[![HVDC converter control · Transferred power · Time (s)](../docs/motion/128.gif)](https://shonzinger-spec.github.io/ee-portfolio/#128)

**Reading the results**

Compare the moderate and severe cases at the start of the disturbance and during recovery. The supply at the sending end is unbalanced from 1.0 to 2.5 s.

| Case | Usable voltage | Lowest power | Settled power | Recovered after |
|---|---|---|---|---|
| 20° imbalance | 96% | 1,590 MW | 1,800 MW | 0.14 s |
| 30° imbalance | 91% | 1,387 MW | 1,620 MW | 0.15 s |

In the moderate case the sending end has enough voltage in reserve. In the severe case it reaches its limit, and the receiving end holds the current 10% below the order.

## Implementation

A Python teaching model of a two-terminal, 12-pulse line-commutated converter (LCC) HVDC link. It calculates positive-sequence AC voltage from three phase phasors, models average rectifier/inverter DC voltages, simulates link-current dynamics, controls current at both ends with a margin between them, limits the current order, and emits idealized 12-pulse firing schedules.

> **Educational simulation only.** This average-value model is not a detailed valve/commutation model, equipment design, protection study, control tuning recommendation, or grid interconnection study.

## Simulation output

![Converter control response in the severe disturbance case](output/severe/control_plot.png)

## Run

Python 3.10+ is required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m hvdc_lcc --scenario examples/phase_imbalance.json --output output/moderate
python -m pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

The CLI writes a JSON summary, time series CSV, and a plot of power, current and angles. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## References

- IEEE Std 1204, *Guide for Planning DC Links Terminating at AC Locations Having Low Short-Circuit Capacities*: <https://standards.ieee.org/ieee/1204/10148/>
- CIGRE, *Guide for planning DC links terminating at AC locations having low short-circuit capacities — Part I*: <https://www.e-cigre.org/publications/detail/068-guide-for-planning-dc-links-terminating-at-ac-locations-having-low-short-circuit-capacities-part-1-acdc-interaction-phenomena.html>

The references provide system context; this project does not claim to implement their procedures or validate an HVDC design.
