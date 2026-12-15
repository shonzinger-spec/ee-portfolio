# Identification method and assumptions

The input and output logs are synchronized, finite, discrete-time arrays with shapes `samples × inputs` and `samples × outputs`. The utility partitions data into past input/output block-Hankel matrices and future input/output block-Hankel matrices. It forms the orthogonal complement of the future-input row space, then projects future outputs obliquely onto the past-I/O row space along future inputs. The implementation computes this without materializing an N-by-N projector. An SVD of that projected matrix gives a truncated extended-observability basis and a latent state sequence. Least-squares regressions on the aligned states estimate A, B, C, and D. This follows the subspace projection and SVD structure documented for N4SID by [SLICOT](https://www.slicot.org/objects/software/shared/docs/slicot_tutorial.pdf#page=79) and the original [Van Overschee and De Moor N4SID paper](https://www.sciencedirect.com/science/article/pii/0005109894902305).

For residuals `w[k] = x[k+1] - A x[k] - B u[k]` and `v[k] = y[k] - C x[k] - D u[k]`, the utility reports sample covariance blocks from their joint covariance:

```text
cov([w, v]) = [[Q, S], [S.T, R]]
```

Finite-data estimates depend on excitation, measurement/process noise, block rows, chosen order, and numerical conditioning. The state matrices are only defined up to a similarity transform; direct element-wise comparison against the synthetic reference matrices is therefore inappropriate. The demo compares Markov parameters `D, CB, CAB, ...`, which remain invariant under a consistent state-coordinate transform.

## Limits

The demo is a stable synthetic two-input/two-output linear plant with independent seeded broadband inputs and generated noise. The `identified_training_state_output_rmse` is an in-sample metric because latent states and matrices are estimated on those same records. The demo's Markov comparison uses known synthetic ground truth. Neither metric establishes accuracy on a real industrial process. Users must validate excitation, synchronization, scaling, order choice, residual assumptions, and independent data splits before using any identified model for analysis or control.

This implementation is a compact educational N4SID-style workflow rather than a validated replacement for a mature package. [Scilab's `sident`](https://help.scilab.org/docs/2026.0.1/en_US/sident.html) is a free open-source alternative backed by SLICOT for discrete state-space identification.
