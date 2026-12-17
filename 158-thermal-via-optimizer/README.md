# PCB thermal-via optimizer

## In plain words

**Where will another copper via do the most to cool a circuit board?**

1. The program divides three board layers into cells connected by thermal resistances and calculates the starting temperature distribution.
2. It tries adding a copper path between layers at candidate sites and keeps the location that most reduces the modeled chip temperature.
3. Compare the temperature drop after the first via with the drop after the last. The changing benefit helps decide when extra holes are of little use.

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
