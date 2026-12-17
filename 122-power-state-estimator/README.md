# Mixed SCADA/PMU AC state estimator

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#122)**

[![Power system state estimation · Normalized residual · Measurement index](../docs/motion/122.gif)](https://shonzinger-spec.github.io/ee-portfolio/#122)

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
