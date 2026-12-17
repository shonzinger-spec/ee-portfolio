# H-tree clock distribution RC optimizer

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#104)**

[![Clock tree skew · Elmore arrival · Sink number](../docs/motion/104.gif)](https://shonzinger-spec.github.io/ee-portfolio/#104)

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
