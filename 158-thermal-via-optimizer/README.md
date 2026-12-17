# PCB thermal-via optimizer (Prompt 158)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#158)**

[![PCB thermal vias · Junction proxy · Vias](../docs/motion/158.gif)](https://shonzinger-spec.github.io/ee-portfolio/#158)

This is a simulated, open source educational engineering project. The tool solves a steady-state three-layer thermal resistance mesh and greedily places plated-copper vias to lower a modeled junction-temperature proxy. It reports per-layer temperatures, via placement, and the objective after each addition.

## Simulation output

![Optimization](output/demo/optimization.svg)

![Temperature map](output/demo/temperature_map.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m thermal_via --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

The example assumes a uniform 12 W heat load and idealized homogeneous layers. The via path includes copper-barrel conduction only; the hole fill is omitted. See [`docs/model.md`](docs/model.md) for equations and the claim boundary.
