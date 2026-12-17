# 65 - Server-blade PSU droop load-share controller (masterless)

## In plain words

**Why might one power supply carry most of a shared load?**

1. Two supplies feed the same bus. Each lowers its target voltage slightly as its own current increases.
2. When demand rises, their voltage settings, wiring resistance and programmed slopes determine how the extra current divides.
3. Compare the final current split with the predicted steady state. Matching bus voltage alone can hide an uneven load split.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#65)**

[![Power supply load sharing · PSU 0 and PSU 1 · Time (s)](../docs/motion/65.gif)](https://shonzinger-spec.github.io/ee-portfolio/#65)

## Simulation output

![Droop share](docs/img/droop_share.png)

## Design and test details

- **What it is:** a closed-loop **simulation of N parallel hot-swappable DC-DC PSUs** tied to a shared server-blade midplane bus, each running an independent **proportional droop law** in its own converter firmware: `V_cmd = V0 − m·I` — no central master controller. The averaged model integrates each output inductor (`L dI/dt = V_cmd − R_o·I − V_bus`) and the bus capacitor (`C dV/dt = ΣI − I_load(t)`) with RK4, and is tested across a **step-load jump** (10 A → 30 A) and a **hot unplug** of one PSU.
- **Why it matters:** on a shared bus, converters without droop fight over the load (the lowest-impedance unit hogs current). Droop makes each unit's reference fall with its own current, so all units settle at the same current automatically. The sign of the droop, the inductor/bus equations, the bus capacitance, and the unplug behavior are each load-bearing — break any one and sharing or stability measurably degrades.
- **What was done:** `droop/model.py` (Params, step-load profile, RK4 `simulate`, closed-form `steady_state`). Verified the usual way: a 13-check validation script, 5 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **13/13** checks pass - simulated steady state matches the analytic solution exactly (V = 11.969994 V at 10 A); with a ±1% output-resistance spread the four PSUs share within **0.19%** of the mean current; per-PSU droop law residual < 0.1 mV; bus droop matches `(m + R̄_o)·I_mean`; the 10→30 A step dips the bus **0.718 V (5.98% of 12 V)** and settles to the analytic 30 A state within 0.000% after 50 ms with no sustained oscillation; hot-unplugging PSU 0 collapses its current to 0 and the remaining three re-share within 0.20% at the 3-PSU analytic voltage. **5/5** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Averaged simulation of a disclosed textbook droop model. No PSU, blade, or midplane hardware; no load-sharing performance claim for any real product.

| Item | Value |
|---|---|
| Converters (simulated) | N = 4, V0 = 12 V, droop m = 10 mV/A, R_o = 1.98–2.02 mΩ, L = 10 µH each, C = 2 mF |
| Sharing @ 10 A | 2.4964–2.5047 A, spread 0.19% of mean |
| Step load | 10 → 30 A at t = 2 s; dip 0.718 V (5.98% of V0); settled < 0.001% err after 50 ms |
| Hot unplug @ 3 s | PSU 0 current → 0; remaining 3 share within 0.20%; V = 11.880 V matches 3-PSU analytic |
| Determinism | RK4, fixed profile, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 13 checks, metrics, figure in docs/img/  (~7 s)
python3 -m pytest                # 5 unit tests  (~17 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (~2 min)
```

The library on its own:

```python
from droop import Params, simulate, steady_state
p = Params()
t, V, I = simulate(p)
v, i = steady_state(p, 30.0)
print(f"bus {V[-1]:.4f} V; currents {I[-1].round(3)} A; analytic {i.round(3)} A")
```

## Engineering why

Steady state is pinned against the closed-form solution (A01/A02), sharing against the mean despite the R_o spread (S01), the droop law per PSU and on the bus (D01/D02), the step transient by dip bounds, settling, absence of sustained oscillation, and conservation (T01–T03, C01), and the hot-unplug by current collapse, re-sharing, the 3-PSU analytic voltage, and conservation (R01–R03, C02). Mutants attack the droop sign, zero droop, the inductor sign, the bus capacitance, the load step, the unplug, the wrong feedback current, and the bus-equation sign.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no PSU hardware was involved.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  A01 bus voltage matches analytic steady state (< 0.1%)   11.969994 vs 11.969994 V   PASS
  A02 all PSU currents match analytic (< 0.5% each)        max rel err 0.000%          PASS
  S01 equal sharing despite R_o spread (< 1%)              spread 0.188%               PASS
  D01 per-PSU droop law residual < 1 mV                    max 0.0000 mV               PASS
  D02 bus droop ~ (m + mean R_o) * mean(I) within 1%       11.96999 vs 11.96999 V      PASS
  T01 step dip within 1-8% of V0                           0.7181 V = 5.98%            PASS
  T02 settles to analytic 30 A state within 0.5% after 50 ms  max err 0.000%           PASS
  T03 no sustained oscillation after step + 50 ms          max settled err 0.0000%     PASS
  C01 conservation at 30 A: sum I = I_load                 30.0000 A                   PASS
  R01 unplugged PSU current collapses to 0                 max |I_0| = 0               PASS
  R02 remaining 3 PSUs re-share equally (< 2%)             spread 0.195%               PASS
  R03 bus after unplug matches 3-PSU analytic (< 0.5%)     11.95985 vs 11.96002 V      PASS
  C02 conservation after unplug: sum I = I_load            30.0000 A                   PASS

13/13 checks passed
exit code 0
```

Figure: `docs/img/droop_share.png` (per-PSU currents and bus voltage across the step load and the hot unplug).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_droop.py .....                                                  [100%]

============================== 5 passed in 17.34s =============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   droop sign flipped (positive droop)      caught      failing: A01, A02, S01, D01, D02, T01, T02, T03, C01, R02, R03, C02
  M2   zero droop (m = 0)                       caught      failing: A01, A02, S01, D01, D02, T02, T03, R03
  M3   inductor dynamics sign flipped (L < 0)   caught      failing: A01, A02, S01, D01, D02, T01, T02, T03, C01, R02, R03, C02
  M4   bus capacitance 1000x too small          caught      failing: A01, A02, S01, D01, D02, T01, T02, T03, C01, R02, R03, C02
  M5   load step removed                        caught      failing: T01, T02, T03, C01, R03, C02
  M6   unplug does not disconnect PSU 0         caught      failing: R01
  M7   droop on neighbor's current              caught      failing: A01, A02, S01, D01, D02, T01, T02, T03, C01, R02, R03, C02
  M8   bus equation sign flipped                caught      failing: A01, A02, S01, D01, D02, T01, T02, T03, C01, R02, R03, C02

8/8 mutants caught
exit code 0
```

## Layout

```
droop/                     model.py (Params, load_profile, RK4 simulate, steady_state)
main.py                    13-check validation script + figure
tests/                     5 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
