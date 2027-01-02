# AC WLS model and limitations

The state vector contains voltage angles for all non-reference buses and voltage magnitudes for every bus. A single reference angle is fixed at zero. The branch model builds a balanced positive-sequence complex Ybus with series impedance and line charging. Measurement functions include bus voltage magnitude/angle, active/reactive injection, and directed branch active/reactive flow. A flow is metered at either end of a line. The nonlinear WLS update uses exact derivatives, variance weighting and shorter steps when a full one would make the fit worse. It fails with an error if the readings do not determine the state, if any voltage or angle would be uncertain by more than 0.5 per unit or radian, or if the steps do not settle within 200.

Bad-data processing uses the largest normalized residual (LNR) iteratively: fit, calculate residual covariance from the linearized gain inverse, remove the largest measurement above threshold, and re-estimate until residuals are acceptable or the rejection limit is reached. A reading is kept if the rest could not determine the state without it. If two readings fit exactly equally badly, neither is removed. Whatever still fails the threshold at the end is listed in `suspects`. Readings whose own error cannot show up in any residual are listed in `unchecked`. This follows standard WLS/LNR practice; see [IEEE's WLS bad-data analysis paper](https://ieeexplore.ieee.org/abstract/document/7455755) and [hybrid SCADA/PMU measurement treatment](https://www.sciencedirect.com/science/article/pii/S0378779611000769). A single outlier can bias the state and residuals can be masked/swamped, so the heuristic is not a guarantee against coordinated or multiple bad data.

## Limits

- The case has five synthetic buses and no real utility telemetry. It is not an IEEE-118 benchmark or operational estimate.
- The network is balanced positive-sequence only; tap changers, phase shifters, breaker status, three-phase unbalance, topology errors, and equipment limits are omitted.
- PMUs contribute voltage magnitude/angle only; current phasors and timestamp alignment are not modeled.
- No sparse solver or large-grid performance tuning is included.
- LNR threshold and rejection count are configurable heuristics. With a threshold of 3 and 17 readings, about 4% of snapshots without bad data lose a good reading. Multiple interacting bad data, leverage points, topology errors, and false-data injection are not guaranteed to be detected.
- No grid operator, NERC, or protection decision should use this educational prototype.
