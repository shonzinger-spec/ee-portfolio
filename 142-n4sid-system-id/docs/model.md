# Identification method and assumptions

The input and output logs are synchronized, finite, discrete-time arrays with shapes `samples × inputs` and `samples × outputs`. Each channel's average is removed and the channel is divided by its spread. The results are converted back, so the model reads `x+ = A x + B (u − u0)`, `y = y0 + C x + D (u − u0)`.

The utility arranges the data into past and future block-Hankel matrices. Future outputs are regressed on past inputs and outputs and on future inputs together. The part explained by the past is the oblique projection of N4SID. An SVD of that part gives a truncated observability basis and a state sequence. Least-squares regressions on the aligned states estimate A, B, C, and D. This follows the subspace projection and SVD structure documented for N4SID by [SLICOT](https://www.slicot.org/objects/software/shared/docs/slicot_tutorial.pdf#page=79) and the original [Van Overschee and De Moor N4SID paper](https://www.sciencedirect.com/science/article/pii/0005109894902305).

For residuals `w[k] = x[k+1] - A x[k] - B u[k]` and `v[k] = y[k] - C x[k] - D u[k]`, the utility reports sample covariance blocks from their joint covariance:

```text
cov([w, v]) = [[Q, S], [S.T, R]]
```

These states are themselves predictions from the past. `w` and `v` are therefore not the plant's own process and measurement noise, but the errors of the best one-step predictor: `R` is the covariance of its output error, and `S R⁻¹` its gain.

## Is the log good enough?

The inputs over two block lengths must reach every pattern with at least a thousandth of the strength of the strongest one. Otherwise, or if a channel never changes, the program stops. The suggested order is the one before the largest relative drop in the singular values.

## Test on unseen data

The model learns from the first 70% of the log. For the rest it gets only the inputs; the unknown starting state is fitted to the first 24 samples, which are then left out of the score. A fit of 100% is perfect and 0% is no better than the average.

Finite-data estimates depend on excitation, measurement/process noise, block rows, chosen order, and numerical conditioning. The state matrices are only defined up to a similarity transform; direct element-wise comparison against the synthetic reference matrices is therefore inappropriate. The demo compares Markov parameters `D, CB, CAB, ...`, which remain invariant under a consistent state-coordinate transform.

## Limits

The demo is a stable synthetic two-input/two-output linear plant with independent seeded broadband inputs and generated noise. The `one_step_rmse_by_output` comes from the data that were learned. The test figures come from later data of the same simulated plant. The demo's Markov comparison uses known synthetic ground truth. Neither metric establishes accuracy on a real industrial process. Users must validate excitation, synchronization, scaling, order choice and residual assumptions before using any identified model for analysis or control.

This implementation is a compact educational N4SID-style workflow rather than a validated replacement for a mature package. [Scilab's `sident`](https://help.scilab.org/docs/2026.0.1/en_US/sident.html) is a free open-source alternative backed by SLICOT for discrete state-space identification.
