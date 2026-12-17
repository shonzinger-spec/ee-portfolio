# Q16.16 fixed-point EKF

## In plain words

**Can a small processor estimate sensor drift without floating-point arithmetic?**

1. The filter predicts a signal and its slowly changing drift, then compares the next sensor reading with that prediction.
2. It updates the estimate using integer values with 16 fractional bits. The program counts calculations that hit the representable limits.
3. Compare estimation error with the saturation count. A smooth estimate can still conceal lost precision or arithmetic clipping.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#118)** · [View the plotting code](scripts/plot_results.py)

[![Fixed-point Kalman filter · True offset and Estimate · Update](../docs/motion/118.gif)](https://shonzinger-spec.github.io/ee-portfolio/#118)

**Reading the results**

Compare the estimated offset with the known drift introduced by the simulator. The tests also exercise a singular matrix and arithmetic saturation. Those checks matter because a smooth-looking estimate can conceal a numerical failure in the update step.

## Implementation

Pure C fixed-point extended Kalman filter for a two-state microvolt-scale drift model. It uses Q16.16 arithmetic, saturation counting, explicit 2×2 matrix inversion, nonlinear measurement prediction/Jacobian, Joseph covariance update, and no dynamic allocation.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh
```

State and measurement values are residual microvolts relative to a nominal sensor calibration point, not absolute volts. The format's integer range is about ±32768 in those units. See [model and limits](docs/model.md); this is a reference implementation, not MCU-qualified signal processing. **Opus review is required before considering it verified.**

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Ekf tracking](docs/img/ekf_tracking.png)
