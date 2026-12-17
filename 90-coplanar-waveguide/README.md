# Grounded CPW impedance and sizing (simulated, open source)

## In plain words

**How wide should a signal trace be when the ground conductors are close beside it?**

1. The model fixes the board material and layer structure, then varies the center conductor width for two gap sizes.
2. It estimates how the electric field is shared between air and board material and uses that to calculate the line impedance.
3. Find where each curve crosses the target impedance. The two widths can differ because nearby ground changes the field even on the same board.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#90)** · [View the source code](cpw/__main__.py)

Compare two waveguides as the center strips widen. The left gap is 0.12 mm and the right gap is 0.20 mm.

[![Coplanar waveguide sizing · 0.12 mm gap and 0.20 mm gap · Width(mm)](../docs/motion/90.gif)](https://shonzinger-spec.github.io/ee-portfolio/#90)

**Reading the results**

Follow the two gap curves at the same width, then find where each crosses 50 Ω. The shift between those crossings illustrates why changing the clearance around an existing trace can require a different trace width.

## Implementation

Prompt 90: a quasi-static grounded coplanar waveguide calculator with complete elliptic integrals evaluated by the arithmetic-geometric mean. It estimates characteristic impedance and effective permittivity, solves for a target width or slot gap, and writes geometry sweeps and plots.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Width gap sweep](docs/img/width_gap_sweep.png)

![Width sensitivity](docs/img/width_sensitivity.png)

## Quick start

```bash
python -m pip install -r requirements.txt
PYTHONPATH=. python -m cpw --output output
PYTHONPATH=. pytest -q
tests/negative_gate.sh
```

Example output defaults to a 0.67 mm trace, 0.20 mm gap, 0.50 mm substrate, εr=4.2, 35 µm copper, and 5 mm coplanar ground. The program writes `summary.json`, `geometry_sweep.csv`, `width_gap_sweep.png`, and `width_sensitivity.png`. `--width-mm`, `--gap-mm`, `--substrate-mm`, `--er`, `--copper-um`, `--ground-width-mm`, `--target-ohm`, and `--output` customize a run.

The zero-thickness/wide-ground comparison is about 52.75 Ω for the example geometry; the default finite-ground/35 µm first-order model is about 50.01 Ω. Those figures are equation-level simulated outputs, not a fabricated-board measurement. Read [the model and limitations](docs/model.md) before using any estimate.

See [test plan](docs/test-plan.md), [verification log](docs/verification.log), and [Opus review request](OPUS_REVIEW_REQUIRED.md). **Independent Opus review is pending.**
