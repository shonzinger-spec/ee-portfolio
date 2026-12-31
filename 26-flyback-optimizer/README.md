# Flyback magnetic design optimizer

## In plain words

**Which transformer design wastes the least power while meeting the electrical constraints?**

1. The search combines candidate cores, winding counts, air gaps and wire sizes from the design inputs.
2. It checks that the converter can deliver its power, the windings fit and the core stays within its limits, then estimates heating in both the wire and the magnetic material.
3. Compare the two loss terms for each surviving design. Adding turns can reduce magnetic stress while increasing wire resistance.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#26)** · [View the source data](results/design.json)

The winding colors compare copper and core loss across candidate designs. The core shape stays fixed.

[![Flyback magnetics · Copper and Core · Candidate rank](../docs/motion/26.gif)](https://shonzinger-spec.github.io/ee-portfolio/#26)

**Reading the results**

The example retains 109 of 1,800 candidates. Each position on the horizontal axis represents a different design. Add its copper and core losses to compare total modeled dissipation, then use the design file to identify the winding and material.

## Implementation

An auditable Python screening tool for comparing flyback core, turns, air-gap, and wire-gauge combinations. It reads core geometry and material-loss coefficients from CSV and calculates the converter's currents from its power, input voltage and duty. For each candidate it estimates flux, air gap, winding fit, copper loss in both windings, core loss and temperature, then ranks those that meet every limit. The output also counts how many candidates each limit rejected.

| Best design for 24 V, 20 W, 100 kHz, 40 µH | Result |
|---|---|
| Core and winding | larger core, 16 turns of AWG20, 1 layer |
| Air gap | 0.52 mm |
| Peak current | 3.33 A (limit 4 A) |
| Copper loss, core loss | 0.33 W, 0.12 W |

All bundled data is explicitly illustrative. The CSV schema accepts values transcribed from manufacturer datasheets, but this repository does not bundle vendor data and does not claim a production-ready magnetic design. Verify material coefficients, waveform convention, fringing, insulation, thermal rise, EMI, and safety clearances with the actual datasheets and hardware process.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Flyback candidates](docs/img/flyback_candidates.png)

## Quick start

Python 3.10+; from this folder run:

```sh
python3 -m pytest -q
bash tests/negative_gate.sh
python3 -m flyback_optimizer --core-data data/cores.csv --material-data data/materials.csv --spec data/example_design.json --output results/design.json
```

The JSON output contains the best feasible candidate and a sorted candidate list. The optimizer reports an explicit infeasible result if no candidate satisfies its constraints. See `docs/model.md` for equations and limitations. The negative gate breaks twenty-two rules one at a time and requires a test to fail for each. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

This project is simulated, open source, and intended for educational screening only. It is not a validated production design or a substitute for manufacturer data or laboratory measurements.
