# MIMO N4SID system identification

## In plain words

**Can a system’s internal dynamics be inferred from a log of commands and responses?**

1. The program removes each channel's average, aligns input and output samples and arranges overlapping stretches of the log into past and future blocks.
2. It finds patterns in the past that help explain future outputs and fits equations for how those patterns evolve under each input.
3. Compare predicted and recorded responses on the last part of the log, which the model has not seen. A persistent pattern in the errors suggests that the fitted model left some behavior unexplained.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#142)** · [View the plotting code](scripts/plot_results.py)

[![MIMO system identification · True response and Identified · Sample](../docs/motion/142.gif)](https://shonzinger-spec.github.io/ee-portfolio/#142)

**Reading the results**

Compare the known and identified impulse responses for the first input and output. Agreement at the first sample checks the immediate response. Later samples reveal how well the estimated model captures the system’s memory. In the example the whole impulse response is within 0.13%. On unseen data the model explains 99% and 98% of the movement of the two outputs.

## Implementation

A Python teaching utility that ingests synchronized input/output logs and estimates a discrete-time MIMO state-space realization using block-Hankel subspace projection, SVD, and least-squares state-space fitting. It reports A, B, C, D, the averages that belong to them, and the covariance blocks Q, S, R of the one-step prediction errors.

Run the synthetic demonstration:

```bash
python -m pip install -r requirements.txt
python -m n4sid --scenario examples/mimo_process.json --output output/demo
python -m pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

Identify a model from your own CSV logs (header row required):

```bash
python -m n4sid --csv plant_log.csv --inputs pump_cmd,valve_cmd --outputs flow,pressure \
  --order 2 --block-rows 12 --output output/identified
```

The summary suggests an order and lists warnings. `test_prediction.csv` compares measured and predicted outputs. Inputs that do not move enough, or not independently, are refused.

The result is a coordinate-dependent realization: state matrices may differ from a reference realization while describing the same input/output behavior. The simulator does not establish plant safety, controller performance, or predictive validity beyond the generated examples.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![N4sid identification](docs/img/n4sid_identification.png)
