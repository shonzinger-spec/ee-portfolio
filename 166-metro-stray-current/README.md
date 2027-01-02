# Metro depot stray-current model

## In plain words

**Where can current leave a metro rail instead of returning through the intended path?**

1. Trains push current into the rails and the substations take it out again. The rails also touch the trackbed, its steel and the soil, slightly.
2. The program treats all these paths as resistors and solves for their voltages as the trains move.
3. Use voltage differences to follow leakage into the surrounding material. The point of greatest leakage can move even when the rail layout stays fixed.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#166)** · [View the plotting code](scripts/plot_results.py)

Positions follow the metro schedules. Roof bars show return currents, with teal for negative values.

[![Metro stray current · Train 1 and Train 2 · Time (s)](../docs/motion/166.gif)](https://shonzinger-spec.github.io/ee-portfolio/#166)

**Reading the results**

The preview shows the train currents. In the lower left plot, current leaves the rails between the trains and comes back near the two substations.

| Case | Largest leaked current | Rail voltage |
|---|---|---|
| As built | 0.10 A | −3.8 to 2.3 V |
| Insulation ten times worse | 1.03 A | −3.8 to 2.3 V |
| One of two substations off | 0.35 A | −14.0 to 6.4 V |

The trains draw up to 1,500 A, so only a tiny part strays. Poor insulation raises it in proportion. A missing substation raises it too, because the current then travels further along the rails. Nearly all of the leaked current flows in the trackbed steel, and very little reaches the soil. None of this predicts material loss.

## Implementation

This Python utility simulates DC leakage from running rails into the trackbed steel and a 2D soil sheet. Trains put driving or braking current into the rails, and the substations on either side share it. It reports voltages, leakage along the track, and the charge that leaves the steel.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Stray current](docs/img/stray_current.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh   # breaks 22 rules one at a time
```

## Limits

This is a synthetic, quasi-static DC, reduced-order network. Soil is a uniform sheet with a weak path to distant earth. Concrete, rebar, rail, train schedules and grounding parameters are illustrative. It does not solve a 3D electromagnetic field, model electrochemistry or predict corrosion rate. Results are not an EN 50122 assessment, grounding safety study, or design approval. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
