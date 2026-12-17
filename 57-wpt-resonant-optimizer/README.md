# 57 - EV wireless resonant charger optimizer (85 kHz WPT, SS + LCC)

## In plain words

**How does poorer alignment affect wireless power transfer?**

1. The model varies how strongly two coils are magnetically coupled. Weaker coupling represents less of the transmitter’s field reaching the receiver.
2. It solves two compensation circuits at each setting and calculates power delivered to the load and lost in the components.
3. Compare efficiency at the same coupling. If the curves overlap, inspect the component currents before concluding that both designs place the same demands on the hardware.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#57)**

The coils move closer as coupling increases. Spacing illustrates the sweep without assigning a physical distance.

[![Wireless charging alignment · SS and LCC · Coupling](../docs/motion/57.gif)](https://shonzinger-spec.github.io/ee-portfolio/#57)

## Simulation output

![Wpt misalignment](docs/img/wpt_misalignment.png)

![Wpt tuning](docs/img/wpt_tuning.png)

## Design and test details

- **What it is:** a mathematical **optimization/analysis solver for an EV wireless power transfer (WPT) resonant inductive charger at 85 kHz**. Transmitter/receiver pads are modeled as coupled inductors (`M = k·√(L1·L2)`, k = coupling = misalignment). A **frequency-domain phasor circuit solver** evaluates system efficiency across coil misalignments for **Series-Series (SS)** and **LCC-primary/series-secondary** compensation, and sweeps tuning capacitances to find the **optimal arrays** (which peak exactly at the analytic `1/(ω²L)` values).
- **Why it matters:** misalignment drops coupling k, which collapses the reflected impedance and the efficiency; the compensation topology decides how much power survives. SS transfers more power at high k but swings wildly with misalignment; LCC holds power flatter. The tuning caps must hit resonance or efficiency craters. The mutual-inductance formula, the reflected-impedance math, and the cap formulas are each load-bearing.
- **What was done:** `wpt/model.py` (disclosed pad values L1=L2=200 µH, R1=2 Ω, R2=0.5 Ω, LF=50 µH, 400 V bus; two-mesh SS solve, nodal LCC solve, misalignment and cap sweeps, analytic SS efficiency). Verified the usual way: a 10-check validation script, 6 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **10/10** checks pass - M = 60 µH at k=0.3 exactly; SS and LCC efficiency at k=0.3 both **93.72%**, matching the reflected-impedance theory to < 0.5%; output power **2.889 kW** at k=0.3; efficiency rises monotonically with k (78.7% → 95.2% over k = 0.1…0.5); **LCC power spread vs misalignment is 5.98x vs SS 17.12x** (LCC flatter); cap sweeps peak at factor 1.0 (C1 = 17.53 nF, C2 = 17.53 nF, Cf = 70.12 nF, Cp = 14.02 nF), pinned exactly against `1/(ω²L)`. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Disclosed textbook circuit model on simulated pad geometry. No EV, no charger hardware, no SAE J2954 / interoperability compliance claim. Deterministic phasor algebra.

| Item | Value |
|---|---|
| Pads (simulated) | L1 = L2 = 200 µH, R1 = 2.0 Ω, R2 = 0.5 Ω; M = k√(L1L2), k ∈ [0.1, 0.5] |
| Circuit | 85 kHz, Vs1 = 4/π·400 V = 509.3 V, RL = 12 Ω; SS 2-mesh and LCC nodal phasor solves |
| Efficiency @ k=0.3 | SS = LCC = 93.72% (theory match < 0.5%); P_out = 2.889 kW |
| Misalignment | eff 78.7% (k=0.1) → 95.2% (k=0.5); LCC power spread 5.98x vs SS 17.12x |
| Optimal caps | C1 = C2 = 17.530 nF, Cf = 70.118 nF, Cp = 14.024 nF = 1/(ω²L), sweeps peak at 1.0x |
| Determinism | phasor algebra, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 10 checks, metrics, figures in docs/img/  (<1 s)
python3 -m pytest                # 6 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (<1 s)
```

The library on its own:

```python
from wpt import solve_ss, solve_lcc, c_ss1, c_ss2, c_lcc_f, c_lcc_p, c_lcc2
r = solve_ss(0.3, c_ss1(), c_ss2(), 12.0)
l = solve_lcc(0.3, c_lcc_f(), c_lcc_p(), c_lcc2(), 12.0)
print(f"SS {r['eff']*100:.1f}% {r['p_out']/1e3:.2f} kW | LCC {l['eff']*100:.1f}% {l['p_out']/1e3:.2f} kW")
```

## Engineering why

The coupling law is pinned exactly (G01), efficiency against the independent reflected-impedance closed form for both topologies (E01/E01b), power level in a fixed window (P01), the misalignment sweep monotonic in efficiency with LCC flatter in power (E02/T03), and the tuning caps both by argmax-of-sweep at 1.0x and by exact formula (T01/T02/T04/T05). Mutants attack the mutual formula, the ω² in the cap formulas, the load, the input-power current, the k-sweep, the LCC shunt-cap formula, Hz-vs-kHz, and the secondary cap.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS). Everything is a phasor simulation on disclosed values.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 M = k sqrt(L1 L2) exactly                          60.00 uH at k=0.3          PASS
  E01 SS efficiency vs theory (< 0.5%)                  93.72% vs 93.72%           PASS
  E01b LCC efficiency vs same theory                     93.72%                     PASS
  P01 SS P_out in [2.5, 3.2] kW                          2.889 kW                   PASS
  E02 efficiency monotone in k (both topologies)         78.7 91.0 93.7 94.7 95.2% PASS
  T03 LCC power flatter than SS vs misalignment          5.98x vs 17.12x            PASS
  T01 SS C1 sweep: max power at factor 1.0               argmax 1.0                 PASS
  T02 SS C2 sweep: max efficiency at factor 1.0          argmax 1.0                 PASS
  T04 LCC C2 sweep: max efficiency at factor 1.0         argmax 1.0                 PASS
  T05 all tuning caps = analytic 1/(w^2 L)               C1/C2 17.530, Cf 70.118, Cp 14.024 nF PASS

10/10 checks passed
exit code 0
```

Figures: `docs/img/wpt_misalignment.png` (efficiency and power vs coupling k, SS vs LCC) and `docs/img/wpt_tuning.png` (P_out vs C1 factor, efficiency vs C2 factor).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_wpt.py ......                                                  [100%]

============================== 6 passed in 0.07s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   mutual = k*L1*L2 (wrong formula)       caught      failing: G01, P01, T03
  M2   C1 formula missing w^2                caught      failing: P01, T03, T01, T05
  M3   load dropped from secondary           caught      failing: E01, P01, E02, T03, T01, T02
  M4   input power from wrong current        caught      failing: E01, E02
  M5   misalignment sweep frozen at k=0.3    caught      failing: E02, T03
  M6   LCC shunt cap missing +Lf             caught      failing: T05
  M7   85 Hz instead of 85 kHz               caught      failing: E01, E01b, P01, T03, T01, T02, T04
  M8   secondary cap 2x off nominal          caught      failing: E01, T01, T02, T05

8/8 mutants caught
exit code 0
```

## Layout

```
wpt/                       model.py (coupled pads, SS/LCC phasor solves, sweeps, analytic eff)
main.py                    10-check validation script + figures
tests/                     6 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
