# Permanent magnet motor speed control

## In plain words

**How does a motor follow a speed command as its electrical angle changes?**

1. Specify a speed reference and integrate the rotor and winding equations.
2. Transform phase currents into rotating coordinates and turn the control outputs into inverter duty cycles.
3. Compare shaft speed with its reference and inspect the current response in the report.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#53)** · [Run data](../docs/data/53.json)

[![Permanent magnet motor speed control](../docs/motion/53.gif)](https://shonzinger.com/lab/#53)

Rotor angle integrates the recorded speed. Opposite pole colors indicate orientation.

## Design notes

- **What it is:** a time-domain **PMSM drive simulation under closed-loop FOC**. Fixed-step **RK4** integrates the stator current and rotor dynamics (`v_d = Rs i_d + Ld di_d/dt − ω_e Lq i_q`, `v_q = Rs i_q + Lq di_q/dt + ω_e(Ld i_d + ψ_f)`, `J dω/dt = Te − Bω − T_L`). **Clarke and Park transformations** convert phase quantities to the dq frame, **decoupled d/q PI current regulators with clamping anti-windup** (plus a speed PI outer loop) generate voltage commands, a **voltage-circle clamp** limits them, and **SVPWM** (six-sector, min-max common-mode injection) produces the phase duties of the average inverter model.
- **Why it matters:** FOC only works if the transforms are exact inverses, the PI regulators don't wind up into saturation, SVPWM reproduces the commanded volt-seconds, and the electrical/mechanical equations have the right signs (back-EMF, cross-coupling). Break any one and the loop diverges or the steady state is wrong.
- **What was done:** `foc/model.py` (disclosed machine: Rs 0.5 Ω, Ld=Lq 0.8 mH, ψ_f 0.05 Wb, p=4, J 0.002, 400 V DC link; transforms, SVPWM, anti-windup PI, RK4, closed-loop run). Verified the usual way: a 19-check validation script, 6 pytest tests, and 10 mutants of the model that the checks must catch.
- **Headline result:** all **19/19** checks pass - Clarke/Park round trips exact to 5.6e-17 and a 100 Hz rotating vector maps to DC (std 3.6e-16); RK4 matches the harmonic oscillator to 2.5e-6 over 1000 steps; SVPWM volt-second equivalence max err 9.2e-14 V with duties in [0,1] and applied v_dq = commanded; anti-windup holds output clamped over 10 saturated steps; closed loop tracks a **0→1500 rpm step (t90 = 0.238 s, end 1500.0 rpm)**, dips only to 1471 rpm on a 0.5 N·m load step and recovers; steady **i_q = 1.706 A vs theory (T_L+Bω)/1.5pψ_f = 1.719 A**, i_d ≈ 0.0002 A, steady-state voltage-equation residuals 0.000 V. **6/6** tests, **10/10** mutants caught.
- **Try it:** `python3 main.py`

Disclosed textbook machine parameters on a simulated motor. No motor or inverter hardware, no drive product claim. Deterministic fixed-step RK4.

| Item | Value |
|---|---|
| Machine (simulated) | Rs 0.5 Ω, Ld = Lq 0.8 mH, ψ_f 0.05 Wb, p = 4, J 0.002 kg·m², B 1e-4, Vdc 400 V |
| Scenario | 0→1500 rpm step at t=0.2 s, 0.5 N·m load at t=0.5 s, 0.8 s @ dt 20 µs |
| Transforms | amplitude-invariant Clarke, Park at θ_e = p·θ_m; round trips exact |
| Control | speed PI (kp 0.3, ki 30) → i_q*, i_d* = 0; current PI (kp 0.8, ki 200) with clamping anti-windup; circle clamp Vdc/√3 |
| SVPWM | 6 sectors, t0/2 common-mode; volt-second err 9.2e-14 V |
| Closed loop | t90 0.238 s, end 1500.0 rpm (0.00% err), load dip 1471 rpm → recovers, i_q 1.706 A vs 1.719 A theory |
| Determinism | fixed-step RK4, bitwise reproducible |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 19 checks, metrics, figure in docs/img/  (~6 s)
python3 -m pytest                # 6 unit tests  (~4 s)
python3 tools/negative_gate.py   # the checks against 10 broken model versions  (~1 min)
```

The library on its own:

```python
from foc import Params, simulate
t, out, _ = simulate(Params())
print(f"speed {out['w_m'][-1]*60/(2*3.14159):.0f} rpm, i_q {out['i_q'][-1]:.2f} A")
```

## Engineering why

Transforms are pinned by exact round trips and the rotating-vector-to-DC property (T01–T04); the integrator against the analytic oscillator (I01); SVPWM by volt-second equivalence over all angles and the duty range (V01–V03); the PI by saturated-step windup bounds (A01/A02); the closed loop by tracking, rise time, load dip/recovery, the torque-balance steady-state current, i_d ≈ 0, low ripple, the voltage-equation residuals, and determinism (S01–S03, C01–C03, E01/E02, D01). Mutants attack the Park signs, Clarke factor, SVPWM vector swap, anti-windup, the voltage limit, the torque law, i_d ref, the integrator, the load, and the back-EMF sign.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS). Everything is a deterministic simulation on disclosed parameters.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  T01 Clarke round trip                                 err 0.0e+00                  PASS
  T02 balanced abc -> alpha=1, beta=0                   exact                        PASS
  T03 Park round trip                                   err 5.6e-17                  PASS
  T04 rotating vector -> DC                             std 3.6e-16                  PASS
  I01 RK4 oscillator vs cos/sin                         err 2.5e-6                   PASS
  V01 SVPWM volt-second equivalence                     max err 9.24e-14 V           PASS
  V02 duties in [0,1]                                   yes                          PASS
  V03 applied v_dq = commanded                          max err 4.97e-14 V           PASS
  A01 anti-windup over 10 saturated steps               u clamped, xint bounded      PASS
  A02 negative saturation clamps                        u = -5.0                     PASS
  S01 speed tracks 1500 rpm within 1%                   1500.0 rpm                   PASS
  S02 90% rise time in (0.05, 0.5) s                    t90 = 0.238 s                PASS
  S03 load dip 0.2-5% + recovery                        1471 -> 1500 rpm             PASS
  C01 steady i_q vs (0.5+B w)/1.5 p psi_f               1.706 vs 1.719 A             PASS
  C02 i_d ~ 0                                           0.0002 A                     PASS
  C03 dq ripple in steady state                         std 0.089 A                  PASS
  E01 Te = 1.5 p psi_f i_q                              0.6000 N m                   PASS
  E02 voltage-equation residuals                        0.000 V                      PASS
  D01 determinism                                       bitwise equal                PASS

19/19 checks passed
exit code 0
```

Figure: `docs/img/foc_response.png` (speed vs reference; i_d/i_q vs i_q reference).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_foc.py ......                                                  [100%]

============================== 6 passed in 4.16s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   Park rotation signs flipped              caught      failing: T03, T04, V03, S01, S03, C01, C02, C03, E02
  M2   Clarke factor halved                     caught      failing: T01, T02, V01, V03, C01
  M3   SVPWM active-vector times swapped        caught      failing: V01, V03, C01, C02, C03, E02
  M4   anti-windup removed                      caught      failing: A01
  M5   voltage circle limit set to 1 V          caught      failing: S01, S02, S03, C01
  M6   torque missing psi_f                     caught      failing: S01, S02, S03, C01, E01
  M7   i_d ref = 5 A instead of 0               caught      failing: C02
  M8   Euler instead of RK4                     caught      failing: I01
  M9   load torque never applied                caught      failing: C01
  M10  back-EMF sign flipped                    caught      failing: E02

10/10 mutants caught
exit code 0
```

## Layout

```
foc/                       model.py (transforms, SVPWM, PI, RK4 plant, closed loop)
main.py                    19-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     10 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
