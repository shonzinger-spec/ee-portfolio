# PCB thermal-via optimizer (Prompt 158)

## In plain words

A thermal via creates a conductive path between board layers. This optimizer adds one via at a time and evaluates where the next connection would reduce the modeled hot spot most. Each addition changes the heat paths available to the next one.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#158)** · [View the source data](output/)

The number of copper vias follows the sweep. Placement is illustrative.

[![PCB thermal vias · Junction proxy · Vias](../docs/motion/158.gif)](https://shonzinger-spec.github.io/ee-portfolio/#158)

**Reading the results**

Compare the temperature change from one via count to the next. Smaller improvements indicate diminishing returns for this placement sequence. The method chooses the best next move it evaluates and does not establish a globally optimal layout.

## Implementation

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
