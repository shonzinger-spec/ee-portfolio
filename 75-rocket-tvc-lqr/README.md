# 75 - Rocket gimbal actuator (TVC) state-space + LQR optimizer

## In plain words

**How much does feedback reduce a rocket’s pitch error after a disturbance?**

1. The model subjects the vehicle to a gust while accounting for engine motion, structural flex and moving fuel.
2. The controller combines estimates of these motions to calculate a corrective engine angle. A second run leaves the feedback off.
3. Compare peak pitch error and the time it takes oscillations to die away. The paired runs isolate the effect of feedback in the model.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#75)**

The two bodies tilt by the open-loop and closed-loop pitch angles.

[![Gimbal control response · Open loop and Closed loop · Time (s)](../docs/motion/75.gif)](https://shonzinger-spec.github.io/ee-portfolio/#75)

## Simulation output

![Tvc response](docs/img/tvc_response.png)

## Design and test details

- **What it is:** a state-space control-loop simulation of a launch vehicle's rocket-engine **gimbaled thrust vector control (TVC)** pitch channel. The plant has 8 states - pitch angle/rate, a fuel-slosh mode, an aero-structural flex mode, and the gimbal actuator servo - with the dynamic matrices written out explicitly. An **LQR controller** is synthesized through the continuous algebraic Riccati equation (CARE, via scipy) with an output-feedback tracking feedforward, and the closed loop is flown through a deterministic **wind-shear gust**.
- **Why it matters:** gimbal TVC is what keeps a rocket pointed where it should be: the actuator torque must dominate the aero/slosh/flex disturbances, the closed loop must be stable, track the commanded pitch, reject the gust, and never drive the gimbal past its mechanical limit. The sign of the control authority, the presence of the slosh/flex modes in A, the Riccati solution, and the feedforward sign are each load-bearing - break any one and the response degrades measurably.
- **What was done:** `tvc/plant.py` (explicit A/B/E/C matrices, gust profile, deterministic RK4 simulator), `tvc/lqr.py` (CARE residual, K = R^-1 B^T X, tracking feedforward N = -1/(C(A-BK)^-1 B)). Verified the usual way: an 11-check validation script, 6 pytest tests, and 8 mutants of the model/controller that the checks must catch.
- **Headline result:** all **11/11** checks pass - open loop has 8 stable eigenvalues with the servo pair at 21.4 rad/s (30 rad/s bandwidth, z=0.7) and a slosh mode at 2.53 rad/s; positive DC control authority C(-A)^-1B = 3.125; CARE residual 2.5e-11; all closed-loop poles in the LHP (max Re = -0.095); step tracking to 0.05 rad within 1.9% at 15 s; under the wind-shear gust the closed loop peaks at 0.071 rad vs 0.130 rad open loop (ratio 0.54) and settles to < 1e-3 rad of the reference; gimbal stays within +/-22.3 deg of the +/-25 deg limit; slosh/flex stay bounded and the slosh mode is verifiably coupled to the wind. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is a simulation of a disclosed textbook lumped model. No launch vehicle, no flight data, and no control-performance claim for any real rocket.

| Item | Value |
|---|---|
| Plant (simulated) | 8 states: pitch/rate, slosh, flex, gimbal servo; rigid 0.8 rad/s z=0.05, slosh 2.5 z=0.03, flex 6.0 z=0.02, servo 30 z=0.7 |
| Controller | LQR via CARE (Q diag, R=10), feedforward N; closed-loop max Re = -0.095 |
| Tracking | ref 0.05 rad; theta(15 s) = 0.0491 rad (1.9% error) |
| Wind shear | deterministic gust at t~2 s; max|theta| CL 0.071 vs OL 0.130 rad (ratio 0.54); settles < 1e-3 rad |
| Limits | gimbal max 22.3 deg within +/-25 deg; |slosh| < 0.23, |flex| < 0.003 |
| Determinism | RK4 + CARE, no randomness |

## Quick start

Python 3 with numpy, scipy (CARE solver) and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 11 checks, metrics, figure in docs/img/  (~3 s)
python3 -m pytest                # 6 unit tests  (~1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model/controller versions  (~30 s)
```

The library on its own:

```python
import numpy as np
from tvc import build_plant, lqr_gain, tracking_feedforward, simulate
p = build_plant()
Q = np.diag([5000., 20., 5., 1., 5., 1., 1., 0.1]); R = np.array([[10.]])
K, X = lqr_gain(p.A, p.B, Q, R)
N = tracking_feedforward(p.A, p.B, p.C, K)
t, x = simulate(p, K, N, t_end=15.0, dt=2e-3, ref=0.05, with_wind=True)
print(f"theta(15s) = {x[-1,0]:.4f} rad, max gimbal = {np.rad2deg(np.abs(x[:,6]).max()):.1f} deg")
```

## Engineering why

The plant matrices are assembled row by row in `build_plant()` with the coupling terms disclosed in the docstring, so each mode is independently checkable: P01/P02 pin the open-loop eigenstructure (servo pair, slosh mode, stability), P03 pins the *sign* of the control authority (a sign-flipped B would otherwise be invisible to LQR, which just flips K - mutant M1 is caught here), L01/L02 pin the CARE solution and closed-loop stability, and S01-S05 pin the closed-loop behavior: tracking accuracy, gust rejection vs open loop, actuator limit, modal bounds, and slosh coupling to the wind. Mutants M3/M4/M7/M8 attack the gain/feedforward path and all fail the sim checks.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no vehicle was flown.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 A is 8x8, B/E 8x1, C 1x8                             A(8, 8) B(8, 1) E(8, 1) C(1, 8)                PASS
  P01 8 open-loop eigenvalues; servo pair + slosh mode    top freqs 21.42, 21.42; closest to slosh 2.50: 2.53 PASS
  P02 open-loop plant stable: all Re < 0                   max Re = -0.0391 PASS
  P03 positive control authority: DC gain u->theta > 0    C(-A)^-1 B = 3.1250 rad per unit u PASS
  L01 CARE residual < 1e-6                                 max residual = 2.46e-11 PASS
  L02 all closed-loop eigenvalues in LHP                   max Re = -0.0948                               PASS
  S01 step tracking: |theta(15s) - ref| < 2%               theta(15s) = 0.04906 rad vs ref 0.05           PASS
  S02 wind shear: CL max|th| < 60% of OL, settles          CL 0.0706 vs OL 0.1304 (ratio 0.542), tail 9.42e-04 PASS
  S03 gimbal within +/-25 deg                              max|delta| = 22.31 deg                         PASS
  S04 slosh/flex bounded under closed loop                 max|sl| 0.224, max|fl| 0.0021                  PASS
  S05 slosh coupled to wind in open loop                   max|sl| OL = 0.0288                            PASS

11/11 checks passed
exit code 0
```

Figure: `docs/img/tvc_response.png` (pitch angle open vs closed loop under the gust; gimbal angle vs its limit).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_tvc.py ......                                                  [100%]

============================== 6 passed in 1.09s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   control authority sign flipped       caught      failing: P03
  M2   slosh mode removed                   caught      failing: S05
  M3   R near zero (unbounded control)      caught      failing: L01, S01, S02, S03, S04
  M4   Riccati solution zeroed              caught      failing: L01, S01, S02
  M5   wind shear silent                    caught      failing: S02, S05
  M6   flex damping negative (unstable)     caught      failing: P02, S01
  M7   gain state order swapped             caught      failing: S01, S02, S03, S04
  M8   feedforward sign flipped             caught      failing: S01, S02

8/8 mutants caught
exit code 0
```

## Layout

```
tvc/                       plant.py (A/B/E/C, gust, RK4 sim), lqr.py (CARE, K, N)
main.py                    11-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
