# Mixed SCADA/PMU AC state estimator

## In plain words

**How can a grid operator estimate voltages when meters give inconsistent readings?**

1. The estimator begins with a network model and a proposed voltage magnitude and angle at each bus.
2. It calculates what each meter would read, compares predictions with observations and adjusts the proposed state, giving more weight to precise measurements.
3. The remaining differences show which readings the fitted network struggles to explain. Those residuals are useful for investigating suspect measurements.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#122)** · [View the source data](output/residuals.csv)

[![Power system state estimation · Normalized residual · Measurement index](../docs/motion/122.gif)](https://shonzinger-spec.github.io/ee-portfolio/#122)

**Reading the results**

The residual plot shows which readings disagree most with the fitted state after normalization. Compare it with the rejection record to follow the injected bad measurement through removal and refitting. A residual points to disagreement without identifying its cause.

## Implementation

A Python WLS state estimator for small balanced transmission-grid snapshots. It builds the complex bus admittance matrix, models bus voltage/injection/branch-flow SCADA measurements plus voltage magnitude/angle PMU measurements, estimates voltage magnitudes and non-reference angles, and iteratively removes the largest normalized-residual measurement above threshold.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/psse-mpl PYTHONPATH=. python -m psse --input examples/grid.json --output output
MPLCONFIGDIR=/tmp/psse-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

The bundled five-bus case is synthetic. Review [model assumptions and limits](docs/model.md); this is not an EMS deployment or operational grid estimate. **Opus review is required before considering it verified.**

## Simulation output

![Estimate](output/estimate.png)
