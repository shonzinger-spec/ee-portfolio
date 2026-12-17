# Dual-channel 1oo2 voting logic (simulated, open source)

## In plain words

**What should a two-sensor monitor do when the sensors disagree?**

1. Each digital sensor value is converted to pressure. Either channel can request a trip if pressure reaches the high threshold.
2. The logic also watches for invalid inputs and persistent disagreement, so a low reading from one sensor cannot silently cancel a high reading from the other.
3. Once the trip latches, inspect what happens when pressure falls. Reset requires a deliberate request and healthy readings that agree.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#96)** · [View the plotting code](scripts/plot_results.py)

[![Dual-channel voting · Channel A and Channel B · Sample](../docs/motion/96.gif)](https://shonzinger-spec.github.io/ee-portfolio/#96)

**Reading the results**

In the first scenario, both readings cross 180 bar together. The trip stays latched as pressure falls. The separate reset tests show how the logic handles manual acknowledgment after both readings return to the reset range.

## Implementation

Prompt 96 is implemented as a synthetic logic demonstration. Two 12-bit sensor codes map to a configurable pressure range. Either channel reaching the high trip limit requests a trip (1oo2 OR vote); a persistent channel disagreement or a detected channel/ADC fault also requests a fail-safe trip. The output latches until manual reset is acknowledged with both channels valid, healthy, agreeing, and below the reset threshold. The sample scenario set demonstrates single-channel high pressure, a drifting channel, and a stuck ADC bit detected by a simulated startup self-test.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Scenarios](docs/img/scenarios.png)

## Run

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/sis-mpl PYTHONPATH=. python -m sis --output output
MPLCONFIGDIR=/tmp/sis-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

Edit [examples/scenarios.json](examples/scenarios.json) for pressure sequences, offsets, and injected hardware faults. Results are written per scenario as CSV and PNG, plus a root `summary.json`.

**This project is not an actual safety instrumented system, safety function, or certified implementation. Do not connect it to a process or use it to make safety decisions.** Its simplified trip/reset logic is illustrative and has no hazard analysis, proof testing, systematic capability evidence, common-cause analysis, certified hardware, or safety lifecycle evidence. Independent Opus review is pending. See [model and boundaries](docs/model.md), [verification log](docs/verification.log), and [review checklist](OPUS_REVIEW_REQUIRED.md).
