# H-tree clock distribution RC optimizer

## In plain words

**Why might two parts of the same chip receive a clock edge at different times?**

1. The program groups clock destinations by position and connects them through a branching tree. It places each branch point where both sides take equally long.
2. Each branch has resistance and must charge its wire and downstream loads. The program estimates those delays for different buffer choices.
3. Subtract the earliest arrival from the latest. A simple tree leaves 5.65 ps of spread. Balancing removes all of it on paper, but small differences between real wires and buffers bring back up to about 5 ps, against a target of 1 ps.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#104)** · [View the source data](output/cts-result.json)

The die shows the simple clock tree with one illustrative routing. Sink heights encode its relative arrival times; balancing makes them equal.

[![Clock tree skew · Simple tree and Balanced tree · Sink number](../docs/motion/104.gif)](https://shonzinger-spec.github.io/ee-portfolio/#104)

**Reading the results**

Compare the earliest and latest sinks. Their difference is the clock skew. The plot and the 3D view show the simple tree next to the balanced one.

| | Simple tree | Balanced tree |
|---|---|---|
| Skew on paper | 5.65 ps | 0 ps |
| Skew on 19 of 20 chips, parts varying by 5% | below 8.5 ps | below 5.2 ps |
| Slowest arrival | 50.9 ps | 47.7 ps |
| Wire | 11.0 mm | 10.6 mm |

The 1 ps target is met on paper only. Reaching it on real chips would take less variation or a different structure, not more balancing.

## Implementation

A deterministic educational model for clock-tree layout on a virtual die. It recursively divides a sink set into median-balanced groups, joins them with rectilinear branches at the point of equal delay, estimates wire R/C, computes sink Elmore arrival times, and exhaustively evaluates uniform buffer choices at selected internal tree levels. Each result is then repeated on 500 chips with random differences.

```bash
python -m pip install -r requirements.txt
PYTHONPATH=. python -m cts_htree --input examples/die.json --output output/cts-result.json
PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 22 rules one at a time
```

The buffer search is bounded to the first 0–6 internal hub levels and enumerates no buffer or one of the configured buffer types per level. The JSON result reports candidate count, worst/earliest sink delays, skew, area, selected buffer levels, and whether the requested skew target was met on paper and with variation. `simple_tree` holds the same for a tree without balancing. The example is synthetic.

This is an RC planning prototype, not a production clock-tree synthesis tool. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Htree arrivals](docs/img/htree_arrivals.png)
