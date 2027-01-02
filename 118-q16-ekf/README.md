# Q16.16 fixed-point EKF

## In plain words

**Can a small processor estimate sensor drift without floating-point arithmetic?**

1. The filter predicts a signal and its slowly changing drift, then compares the next sensor reading with that prediction.
2. It updates the estimate using integer values with 16 fractional bits. The program counts calculations that hit the representable limits and refuses a step that does.
3. Compare estimation error with the saturation count. A smooth estimate can still conceal lost precision or arithmetic clipping.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#118)** · [View the plotting code](scripts/plot_results.py)

[![Fixed-point Kalman filter · True offset and Estimate · Update](../docs/motion/118.gif)](https://shonzinger-spec.github.io/ee-portfolio/#118)

**Reading the results**

Compare the estimated offset with the known drift introduced by the simulator. The tests also run the same filter in floating point. For offsets from 20 to 11,000 µV the two differ by less than 0.005 µV. That check matters because a smooth-looking estimate can conceal a numerical failure in the update step.

## Implementation

Pure C fixed-point extended Kalman filter for a two-state microvolt-scale drift model. It uses Q16.16 arithmetic, saturation counting, a full-precision 2×2 gain calculation, nonlinear measurement prediction/Jacobian, Joseph covariance update, and no dynamic allocation.

```bash
./scripts/run_tests.sh
./tests/negative_gate.sh   # breaks 21 rules one at a time
```

State and measurement values are residual microvolts relative to a nominal sensor calibration point, not absolute volts. The usable range is about ±11,500 µV. Start with `q16_ekf_init_at` and the first reading when the offset may exceed a few thousand. `q16_ekf_step` returns false when a value does not fit, and then keeps the previous estimate. This is a reference implementation, not MCU-qualified signal processing. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Ekf tracking](docs/img/ekf_tracking.png)
