# Prompt 122 acceptance checklist

- [x] AC WLS state vector with reference angle and complex Ybus model.
- [x] Mixed SCADA voltage/injection/flow plus PMU voltage magnitude/angle observations.
- [x] Finite-difference Jacobian, variance weighting, damped update, observability check.
- [x] Iterative largest-normalized-residual bad-data removal and re-estimation.
- [x] Synthetic case, JSON summary, residual CSV, estimate plot, exact/noisy/outlier/unobservable tests.
- [x] Isolated bad-data-filter mutant is detected.
- [ ] Independent Opus review of measurement equations, covariance normalization, and rejection behavior.
- [ ] Benchmark against a validated IEEE test case and trusted power-system estimation library before engineering use.
