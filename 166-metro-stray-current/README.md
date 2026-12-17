# Metro depot stray-current model

## In plain words

**Where can current leave a metro rail instead of returning through the intended path?**

1. The model places moving current sources along a rail connected through the trackbed to reinforcement and soil.
2. It represents the possible return paths as resistors and solves for their voltages as the trains move.
3. Use voltage differences to follow leakage into the surrounding material. The point of greatest leakage can move even when the rail layout stays fixed.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#166)** · [View the plotting code](scripts/plot_results.py)

Positions follow the metro schedules. Roof bars show return currents, with teal for negative values.

[![Metro stray current · Train 1 and Train 2 · Time (s)](../docs/motion/166.gif)](https://shonzinger-spec.github.io/ee-portfolio/#166)

**Reading the results**

The preview shows the scheduled train currents. Use the spatial plots below to inspect where current leaves or re-enters the return path at a selected instant. The exposure calculation is a screening measure and cannot predict material loss by itself.

## Implementation

This Python utility simulates DC rail leakage into a concrete trackbed, reinforcement grounding mesh and 2D soil resistor grid. Moving trains inject scheduled traction or regenerative current into a rail, and two return stations provide the modeled rail return paths. It reports rail/rebar/soil potentials, leakage-current profiles and an outward rebar-current exposure proxy.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Stray current](docs/img/stray_current.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

## Limits

This is a synthetic, quasi-static DC, reduced-order network. Soil is a uniform 2D finite-volume resistor sheet referenced to remote earth through lumped shunts. Concrete, rebar, rail, train schedules and grounding parameters are illustrative. It does not solve a 3D electromagnetic field, model electrochemistry or predict corrosion rate. Results are not an EN 50122 assessment, grounding safety study, or design approval. See [`docs/model.md`](docs/model.md).
