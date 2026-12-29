# Project 17 — Battery electrothermal and thermal-runaway simulator (simulated, open source)

## In plain words

**Why can a battery keep warming even after the load changes?**

1. The model uses current to update charge and calculate internal heating. The cell also exchanges heat with its surroundings.
2. Each time step carries the previous temperature forward. A separate illustrative reaction can add heat as the cell gets hotter.
3. Compare heat entering and leaving the cell. Temperature continues to rise whenever heating exceeds cooling, even if current has already fallen.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#17)** · [View the source data](docs/scenario_results.csv)

The column tracks cell temperature over the recorded range.

[![Battery temperature scenarios · Nominal cell · Time (s)](../docs/motion/17.gif)](https://shonzinger-spec.github.io/ee-portfolio/#17)

**Reading the results**

The nominal run starts at 25 °C and peaks around 26.3 °C. Use the scenario plot below to compare that gradual change with the hot-start case. The reaction parameters are illustrative, so the traces cannot establish a safe operating temperature.

## Implementation

A small, reproducible Python model for exploring how current, state of charge, cell temperature, and an illustrative exothermic side reaction interact in a single lithium-ion cell. It combines coulomb counting, a first-order polarization branch, an OCV lookup curve, resistive/polarization heat, lumped heat loss, and Arrhenius reaction heat. Current is positive on discharge and negative on charge. The fixed-step input profile is interpreted as piecewise constant from each sample to the next.

## Simulation output

![Battery temperature under different operating scenarios](docs/scenario_plot.png)

## Run

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m pytest
python run_simulation.py
```

The run creates `docs/scenario_results.csv` and `docs/scenario_plot.png`. `docs/simulation_run.log` records the captured command output. The nominal and abuse scenarios share a 3 A discharge profile. The abuse case is initialized at 100 °C and uses deliberately accelerated, uncalibrated reaction parameters to make thermal feedback visible in a short demonstration run. Integration stops at the configured thermal limit, or when the cell is empty on discharge or full on charge, and returns the crossing time. A start at or above the thermal limit is rejected. Outputs are generated from the model and are not measured cell data.

## Model and limits

The model is an educational lumped-parameter demonstration, not a validated cell model, battery management system, hazard analysis, or safety certification. Parameters and the piecewise-linear OCV curve are illustrative. The reaction fraction is a simplified single Arrhenius process and does not represent the many chemistry-specific degradation or thermal-runaway mechanisms. There is no cycle-aging or calendar-aging model, so capacity and resistance stay fixed. There is no reversible (entropic) heat, spatial temperature field, venting, propagation, cell-to-cell coupling, or validated cutoff logic. Temperature/SOC status labels report when a model threshold is crossed; they do not predict safe operation. Do not use outputs to set charge limits or make safety decisions.

The tests compare heating, cooling, polarization and reaction heat with hand calculations. `python tools/negative_gate.py` breaks ten model terms one at a time and confirms a test fails each time. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
