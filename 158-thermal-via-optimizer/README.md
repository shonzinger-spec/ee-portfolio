# PCB thermal-via optimizer

## In plain words

**Where will another copper via do the most to cool a circuit board?**

1. The program divides three board layers into cells connected by thermal resistances and calculates the starting temperature distribution.
2. It tries a copper path between the layers at every allowed place and keeps the best one. Then it moves earlier vias if that helps.
3. Compare the temperature drop after the first via with the drop after the last. The changing benefit helps decide when extra holes are of little use.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#158)** · [View the source data](output/)

Each pin stands for about three vias. Placement is illustrative.

[![PCB thermal vias · Junction proxy · Vias](../docs/motion/158.gif)](https://shonzinger-spec.github.io/ee-portfolio/#158)

**Reading the results**

The first via cools the chip by 14 °C, the twenty-fifth by 1 °C.

| Vias | Pattern found | Even square grid |
|---|---|---|
| 0 | 195 °C | |
| 4 | 163 °C | 179 °C |
| 9 | 148 °C | 161 °C |
| 16 | 136 °C | 143 °C |
| 25 | 128 °C | 133 °C |

The best places are close to the middle of the chip, where it is hottest. With few vias, placement matters a lot. With many, an ordinary grid does nearly as well. At 12 W this chip stays too hot even with 25 vias. The search does not prove that its pattern is the best possible.

## Implementation

This is a simulated, open source educational engineering project. The tool solves a steady three-layer heat network with 1 mm cells and places plated vias to lower the estimated chip temperature. It reports the temperature map, the via positions and the temperature for every number of vias.

## Simulation output

![Optimization](output/demo/optimization.png)

![Temperature map](output/demo/temperature_map.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m thermal_via --config examples/demo.json --out output/demo
tests/negative_gate.sh   # breaks 20 rules one at a time
```

The example assumes 12 W spread evenly over the chip pad and ideal copper layers. Only the copper sleeve of a via conducts. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
