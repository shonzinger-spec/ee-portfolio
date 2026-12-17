# AC traction substation profile (Prompt 164)

## In plain words

Two freight trains change where they draw or return power as they move along an electrified corridor. The model calculates the resulting voltage at the trains and how unevenly the substations load the upstream three-phase supply.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#164)** · [View the plotting code](scripts/plot_results.py)

Positions follow the freight schedules. Roof bars show power magnitude, with teal for regeneration.

[![Traction substation demand · Train 1 and Train 2 · Time (s)](../docs/motion/164.gif)](https://shonzinger-spec.github.io/ee-portfolio/#164)

**Reading the results**

Find intervals of positive and negative power. Compare their positions and substation connections in the model. The sum of their power alone cannot explain the voltage at each pantograph.

## Implementation

This simulated, open source utility estimates quasi-static pantograph voltage and upstream phase unbalance for a 25 kV, 50 Hz corridor. Three substations connect single-phase traction transformers across AB, BC, and CA pairs on an equivalent three-phase 110 kV source. Moving freight trains draw traction, coast, and regenerate along a 30 km catenary.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Traction profile](docs/img/traction_profile.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

## Limits

The model is a fundamental-frequency phasor calculation. It uses lumped equivalent impedances, nearest-substation feeding, constant-PF constant-power train loads, and a simple negative-sequence VUF. It omits autotransformer-fed 2×25 kV details, transformer vector groups beyond phase-pair assignment, harmonics, distributed line capacitance, faults, protection, substation controls, and real train trajectories. Values are illustrative and not planning or design approval results. See [`docs/model.md`](docs/model.md).
