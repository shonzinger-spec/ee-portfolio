# AC traction substation profile

## In plain words

**How do moving freight trains change the load on neighboring substations?**

1. The timetable gives each train a position and a power request at every sample. Braking can make the request negative as energy returns to the line.
2. The model updates electrical distances to substations and solves for current and voltage at the train connections. Trains fed by the same substation pull each other's voltage down.
3. Compare train voltage with upstream phase loading. The same total demand can produce different results when the trains draw power at different locations.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#164)** · [View the plotting code](scripts/plot_results.py)

Positions follow the freight schedules. Roof bars show power magnitude, with teal for regeneration.

[![Traction substation demand · Train 1 and Train 2 · Time (s)](../docs/motion/164.gif)](https://shonzinger-spec.github.io/ee-portfolio/#164)

**Reading the results**

Find intervals of positive and negative power. Compare their positions and substation connections in the model. The sum of their power alone cannot explain the voltage at each pantograph.

## Implementation

This simulated, open source utility estimates quasi-static pantograph voltage and upstream phase unbalance for a 25 kV, 50 Hz corridor. Three substations connect single-phase traction transformers across AB, BC, and CA pairs on an equivalent three-phase 110 kV source. Three moving freight trains draw traction, coast, and regenerate along a 30 km catenary. Trains fed by one substation share its transformer and any line they have in common. Voltages outside 19 to 27.5 kV are flagged, and a train that passes the end of the line leaves the simulation.

| Example, 15 minutes | Result |
|---|---|
| Train voltage | 24.40 to 25.02 kV |
| Largest voltage drop | 2.39% |
| Voltage unbalance on the 110 kV side | at most 0.12%, average 0.07% |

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

The negative gate breaks nineteen rules one at a time and requires a test to fail for each. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
