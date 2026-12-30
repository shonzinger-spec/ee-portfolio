# Dual-channel 1oo2 voting logic (simulated, open source)

## In plain words

**What should a two-sensor monitor do when the sensors disagree?**

1. Each sensor sends a 4–20 mA signal that is converted to pressure. A broken wire reads 0 mA, so it cannot be mistaken for zero pressure. Either channel can request a trip if pressure reaches the high threshold.
2. The logic also watches for invalid inputs and persistent disagreement, so a low reading from one sensor cannot silently cancel a high reading from the other.
3. Once the trip latches, inspect what happens when pressure falls. Reset requires a new button press and healthy readings that agree.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#96)** · [View the plotting code](scripts/plot_results.py)

[![Dual-channel voting · Channel A and Channel B · Sample](../docs/motion/96.gif)](https://shonzinger-spec.github.io/ee-portfolio/#96)

**Reading the results**

In the first scenario, only channel A crosses 180 bar, and that is enough to trip. The trip stays latched as pressure falls. The last scenario shows the reset: a press at 170 bar is refused, holding the button does nothing, and a new press at 120 bar is accepted.

## Implementation

This is a synthetic logic demonstration. Two 12-bit codes read 4–20 mA transmitters scaled to 0–250 bar. Either channel reaching the high trip limit requests a trip (1oo2 OR vote); three disagreements in the last ten samples, an open or shorted sensor loop, or an ADC self-test fault also requests a trip. The logic powers up tripped. The output latches until the acknowledgment is released and pressed again with both channels healthy, agreeing, and below the reset threshold. The five sample scenarios show single-channel high pressure, a drifting channel, a stuck ADC bit, both sensor loops open, and a reset.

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

Edit [examples/scenarios.json](examples/scenarios.json) for pressure sequences, offsets, acknowledgment samples (`ack_samples`), and injected hardware faults. Results are written per scenario as CSV and PNG, plus a root `summary.json`.

**This project is not an actual safety instrumented system, safety function, or certified implementation. Do not connect it to a process or use it to make safety decisions.** Its simplified trip/reset logic is illustrative and has no hazard analysis, proof testing, systematic capability evidence, common-cause analysis, certified hardware, or safety lifecycle evidence. See [model and boundaries](docs/model.md), [verification log](docs/verification.log), and [review record](OPUS_REVIEW_REQUIRED.md).
