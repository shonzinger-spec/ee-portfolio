# 55 - SiC traction inverter thermal Foster network (transient T_j)

## In plain words

**How hot does an inverter chip get during a brief burst of acceleration?**

1. The model converts the vehicle’s changing power demand into estimated heat loss in a switching device.
2. Several thermal paths respond at different speeds. Each retains part of its previous temperature rise as the next loss sample arrives.
3. Adding those rises to the reference temperature gives the junction temperature. A short burst and a sustained load with the same peak power can produce different temperatures.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#55)**

Chip color follows junction temperature from cool blue to warm orange. Fin geometry is illustrative.

[![Inverter junction temperature · Junction · Time (s)](../docs/motion/55.gif)](https://shonzinger-spec.github.io/ee-portfolio/#55)

## Simulation output

![Foster tj](docs/img/foster_tj.png)

## Design and test details

- **What it is:** a thermal profiling utility that computes the **transient silicon junction temperature T_j** of a SiC MOSFET traction-inverter leg during an **aggressive 0→120 km/h acceleration profile** (12 s, then cruise, 20 s total). A simulated 800 V vehicle model (1800 kg, aero drag, rolling resistance) gives the mechanical power; the SVM current approximation `I = P/(1.5·Vdc·m)` gives the phase current. Per-switch **conduction loss** uses temperature-dependent curves (`Vce = V0(1+α_T·ΔT) + Rds(on)(T)·I`, with `Rds(on) = r25(1+β_T·ΔT)`) and **switching loss** `P_sw = f_sw·k_sw(1+γ_T·ΔT)·Vdc·I_pk/π`. These losses drive a **4-stage lumped Foster RC network** (R = 4/6/8/12 mK/W, C = 2 m/10 m/50 m/20 J/K) solved **exactly per timestep with a matrix exponential** (zero-order-hold update).
- **Why it matters:** the Foster chain's DC gain must equal ΣR (the module's R_th j-c), each stage's τ = R·C sets the transient shape, and the loss tempcos create feedback — hotter junction → more loss → hotter. The exact expm update, the correct chain topology, and the T-dependent loss curves are each load-bearing.
- **What was done:** `thermal/model.py` (disclosed vehicle, loss, and Foster constants; exact ZOH step response; full profile run). Verified the usual way: a 13-check validation script, 6 pytest tests, and 11 mutants of the model that the checks must catch.
- **Headline result:** all **13/13** checks pass - A tridiagonal with negative eigenvalues and DC gain exactly 0.0300 K/W = ΣR; 200 W step saturates at exactly Ta + P·ΣR and the single-stage case matches `1−e^(−t/RC)` to 8e-15 K; Vce 2.0→3.1 V and Rds(on) 8→13 mΩ from 25→150 °C exactly per the disclosed tempcos; switching tempco ratio exactly 1.75; profile peaks at 195.7 A at end of accel; **T_j peaks at 89.7 °C at t = 12 s and cools to 43.7 °C at cruise**, always under the passivity bound P_max·ΣR. **6/6** tests, **11/11** mutants caught.
- **Try it:** `python3 main.py`

Disclosed textbook-style model on a simulated 800 V vehicle and simulated pad/module values. No SiC datasheet data, no vehicle, no thermal-design or reliability claim. Deterministic (exact expm, no randomness).

| Item | Value |
|---|---|
| Vehicle (simulated) | 1800 kg, 0→33.3 m/s in 12 s, then hold; 800 V bus, f_sw 10 kHz, m = 0.8 |
| Current | peak 195.7 A rms at end of accel; cruise ~13 A |
| Loss model | P_cond = 0.5·I·Vce(T,I); P_sw = f_sw·0.5µ·Vdc·I_pk/π·(1+0.006ΔT); tempcos 0.004 / 0.005 / 0.006 per K |
| Foster network | 4 stages, ΣR = 0.0300 K/W, τ = 8 µs…0.24 s; exact expm ZOH, dt 10 ms |
| T_j result | peak 89.7 °C @ 12 s, cruise 43.7 °C, ambient 40 °C; bound P_max·ΣR = 50.4 K |
| Determinism | matrix exponential per step, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 13 checks, metrics, figure in docs/img/  (<1 s)
python3 -m pytest                # 6 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 11 broken model versions  (<1 s)
```

The library on its own:

```python
from thermal import Params, simulate_profile, step_response_exact
s = simulate_profile(Params())
print(f"T_j peak {s['t_j'].max():.1f} C at {s['t'][s['t_j'].argmax()]:.0f} s")
ts, xs = step_response_exact(Params(), 200.0, t_end=60.0)
print(f"200 W step: T_j(60 s) = {40 + xs[-1,0]:.2f} C")
```

## Engineering why

The Foster state-space is pinned structurally (G01 tridiagonal, conservative interior rows, ambient sink, negative eigenvalues) and by its DC gain (G02 = ΣR). The solver is pinned against saturation (S01) and the single-stage analytic exponential (S02). The loss curves are pinned at 25 °C and in their tempcos exactly (C01–C03, W01–W02). The profile run is pinned to the ramp shape, the SVM current law, a peak-temperature window with cruise cool-down, and the passivity bound (P01/P02/T01/T02). Mutants attack the stage count, the expm sign, the DC gain, both conduction tempcos, the switching Vdc and tempco, the profile, the 1.5 current factor, the T-feedback, and the integrator.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS). Everything is a deterministic simulation on disclosed values.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 A tridiagonal, conservative, stable              max real eig -4.15        PASS
  G02 DC gain = sum R exactly                          0.0300 vs 0.0300 K/W      PASS
  S01 step saturates at Ta + P*sum(R)                  6.0000 vs 6.0000 K        PASS
  S02 single stage = 1-exp(-t/RC)                      max err 7.99e-15 K        PASS
  C01 Vce(T) increasing, exact at 25 C                 2.000 -> 3.100 V          PASS
  C02 conduction loss grows with I and T               100 < 280 < 440 W         PASS
  C03 Rds(on)(T) = r25(1+B_T dT)                       8.0 -> 13.0 mOhm          PASS
  W01 switching loss grows with I and T                180.0 / 360.1 / 630.1 W   PASS
  W02 switching tempco ratio exact                     1.7500 vs 1.7500          PASS
  P01 speed ramps to v_max at t_acc                    119.9 km/h                PASS
  P02 I = P/(1.5 Vdc m), peaks at t_acc                195.7 A                   PASS
  T01 T_j peaks at end of accel, cools at cruise       89.7 C peak, 43.7 C cruise PASS
  T02 T_j <= Ta + P_max*sum(R) always                  49.7 <= 50.4 K            PASS

13/13 checks passed
exit code 0
```

Figure: `docs/img/foster_tj.png` (speed + phase current over the profile; T_j profile run vs 200 W step response).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_thermal.py ......                                              [100%]

============================== 6 passed in 0.25s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   last Foster stage dropped                caught      failing: T01
  M2   expm update sign flipped                 caught      failing: S01, S02, T01
  M3   DC gain (sum R) doubled                  caught      failing: G02, S01, S02, T01, T02
  M4   Vce tempco negated                       caught      failing: C01
  M5   Rds(on) tempco dropped                   caught      failing: C03
  M6   switching loss missing Vdc               caught      failing: T01
  M7   profile frozen at v_max                  caught      failing: P01, P02, T01
  M8   current missing 1.5 factor               caught      failing: P02, T01
  M9   losses halved (T-feedback ignored)       caught      failing: T02
  M10  Euler 10x step instead of expm           caught      failing: S01, S02
  M11  switching tempco dropped                 caught      failing: W01, W02

11/11 mutants caught
exit code 0
```

## Layout

```
thermal/                   model.py (vehicle profile, loss curves, Foster matrices, exact expm solver)
main.py                    13-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     11 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
