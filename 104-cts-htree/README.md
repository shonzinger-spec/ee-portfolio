# H-tree clock distribution RC optimizer

## In plain words

**Why might two parts of the same chip receive a clock edge at different times?**

1. The program groups clock destinations by position and connects them through a branching tree.
2. Each branch has resistance and must charge its wire and downstream loads. The program estimates those delays for different buffer choices.
3. Subtract the earliest arrival from the latest. The best example still has about 5.74 ps of spread against a 1 ps target, so the search exposes a missed requirement.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#104)** · [View the source data](output/cts-result.json)

The die shows the clock tree with one illustrative Manhattan routing. Sink heights encode relative arrival times.

[![Clock tree skew · Elmore arrival · Sink number](../docs/motion/104.gif)](https://shonzinger-spec.github.io/ee-portfolio/#104)

**Reading the results**

Compare the earliest and latest sinks. Their difference is the clock skew. The best configuration in this example produces about 5.74 ps of skew and misses the 1 ps target, so the result shows the limit of the buffer choices explored by the search.

## Implementation

A deterministic educational model for clock-tree layout on a virtual die. It recursively divides a sink set into median-balanced groups, connects their hubs with rectilinear Manhattan branches, estimates wire R/C, computes sink Elmore arrival times, and exhaustively evaluates uniform buffer choices at selected internal tree levels.

```bash
python -m pip install -r requirements.txt
PYTHONPATH=. python -m cts_htree --input examples/die.json --output output/cts-result.json
PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

The buffer search is bounded to the first 0–6 internal hub levels and enumerates no buffer or one of the configured buffer types per level. The JSON result reports candidate count, worst/earliest sink delays, skew, area, selected buffer levels, and whether the requested skew target was met. The example is synthetic and deliberately reports if the 1 ps target is missed.

This is an RC planning prototype, not a production clock-tree synthesis tool. See [the model and limitations](docs/model.md). **Opus independent review is required before this project is considered verified.**

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Htree arrivals](docs/img/htree_arrivals.png)
