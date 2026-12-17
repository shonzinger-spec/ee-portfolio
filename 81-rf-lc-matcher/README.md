# 81 - RF LC matching network synthesis utility (L / Pi / T to 50 ohm + VSWR)

## In plain words

**Which combination of coils and capacitors makes a radio load look matched?**

1. The calculator takes a load impedance, a source impedance and an operating frequency.
2. It solves alternative arrangements of inductors and capacitors, then independently calculates the input impedance of each candidate.
3. A candidate is useful when the source sees the desired resistance and little residual reactance. The component values show how different networks can reach the same match.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#81)**

[![LC matching networks · L match and Pi match · Frequency(GHz)](../docs/motion/81.gif)](https://shonzinger-spec.github.io/ee-portfolio/#81)

## Simulation output

![Vswr curves](docs/img/vswr_curves.png)

## Design and test details

- **What it is:** an algebraic synthesis tool that takes an arbitrary complex load impedance - here a highly reactive antenna-like 30 + j40 ohm at 2.4 GHz - and solves in closed form for the exact L and C component values of an **L**, **Pi**, or **T** matching network that presents 50 ohm at the input. It also maps **VSWR curves** versus frequency for each synthesized network.
- **Why it matters:** a mismatched antenna reflects power (here VSWR = 3.0 bare). The matching network must transform the complex load to exactly 50 + j0 at the design frequency - which is only true if the solver handles the load *reactance* correctly (absorbing X_L into a series arm, or carrying the load susceptance through the Pi transform) and if the components then disperse with frequency by the true physical laws (X_L = wL, X_C = -1/(wC)). Getting the Q formulas, the virtual-resistance transforms, or the L/C laws wrong leaves residual mismatch that the VSWR curve exposes.
- **What was done:** `matcher/matcher.py` - closed-form `solve_l` / `solve_pi` / `solve_t` for complex loads, independent `z_in_l` / `z_in_pi` / `z_in_t` evaluators, physical L/C component scaling, VSWR. Verified the usual way: a 13-check validation script, 9 pytest tests, and 8 mutants of the synthesis that the checks must catch.
- **Headline result:** all **13/13** checks pass - all three networks give Z_in = 50.000000000 + j~1e-15 ohm at 2.4 GHz; L-match Q = 0.8165 = sqrt(50/30 - 1) with series C = 4.28 pF and shunt C = 1.08 pF; Pi (R_v = 20 ohm) q2 = 1.2247, u = 35.59 ohm; T (R_v = 150 ohm) load arm X2 = 20 ohm absorbs X_L exactly (X2 + X_L = q1 R_L = 60); VSWR at design < 1.0001 for all three; bare-load VSWR = 3.000 (|Gamma| = 0.5); over 2.0-2.8 GHz the Pi VSWR minimum lands exactly on 2.4 GHz and the L curve rises monotonically away from it (1.153 at 2.0 GHz, 1.160 at 2.8 GHz). **9/9** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is algebra on textbook formulas. No impedance was measured, no components exist, and nothing is a claim about a real antenna or product.

| Item | Value |
|---|---|
| Load / target (simulated) | Z_L = 30 + j40 ohm at 2.4 GHz; Z0 = 50 ohm |
| L-match | series-first; Q = 0.8165; series C = 4.28 pF, shunt C = 1.08 pF; Z_in = 50 + j8.7e-15 |
| Pi-match | R_v = 20 ohm; q2 = 1.2247; u = 35.59 ohm; Z_in = 50 + j8.7e-15 |
| T-match | R_v = 150 ohm; X2 = 20 ohm (X2 + X_L = q1 R_L = 60); Z_in = 50 exactly |
| VSWR | bare load 3.000 (|G| = 0.5); matched < 1.0001 at 2.4 GHz; min at 2.4 GHz over 2.0-2.8 GHz; L: 1.153 @ 2.0 GHz, 1.160 @ 2.8 GHz |
| Determinism | closed-form algebra, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 13 checks, metrics, figure in docs/img/  (~1 s)
python3 -m pytest                # 9 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the solver  (~3 s)
```

The library on its own:

```python
from matcher import build_pi, vswr
net = build_pi(complex(30, 40), 50.0, rv=20.0, f0=2.4e9)   # Pi-match
print(f"Z_in at 2.4 GHz: {net.z_in(2.4e9):.3f} ohm")
print(f"VSWR at 2.4 GHz: {net.vswr(2.4e9):.6f}, at 2.8 GHz: {net.vswr(2.8e9):.3f}")
```

## Engineering why

Each topology is pinned by an analytic identity, not by the solver re-checking itself: the L-match Q must equal sqrt(Z0/R_L - 1) with X_L absorbed into the series arm (L01/L02); the Pi-match must satisfy the virtual-resistance transform u = sqrt(R_v/G - R_v^2) *including the load susceptance* (P01/P03 - mutant M4 drops it and fails); the T-match shunt must carry (q1+q2)/R_v and its load-side series arm must absorb X_L (T01/T02 - mutants M5/M6 fail). VSWR is verified against the reflection-coefficient definition (V02), and the frequency sweep uses the physical L/C laws - mutant M8 swaps them and S03 catches it.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is algebra/simulation; no hardware was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  L01 L-network input impedance at 2.4 GHz = 50 ohm        Z_in = 50.000000000 + j8.67e-15 ohm            PASS
  L02 loaded Q matches sqrt(Z0/R_L - 1)                    Q = 0.816497 (expected 0.816497)               PASS
  L03 series/shunt elements capacitive ...                 series C = 4.277 pF, shunt C = 1.083 pF        PASS
  P01 Pi-network input impedance at 2.4 GHz = 50 ohm       Z_in = 50.000000000 + j8.67e-15 ohm            PASS
  P02 source-side Q matches sqrt(Z0/R_v - 1)               q2 = 1.224745 (expected 1.224745)              PASS
  P03 load-side transform u matches sqrt(R_v/G - R_v^2)    u = 35.590261 ohm (expected 35.590261)         PASS
  T01 T-network input impedance at 2.4 GHz = 50 ohm        Z_in = 50.000000000 + j0.00e+00 ohm            PASS
  T02 load-side series arm absorbs X_L ...                 X2 = 20.0000 ohm, X2 + X_L = 60.0000 = q1*R_L PASS
  V01 VSWR < 1.0001 at 2.4 GHz for L, Pi and T             L 1.00e+00, Pi 1.00e+00, T 1.00e+00            PASS
  V02 bare-load VSWR ... -> 3.0                           VSWR(Z_L) = 3.000000, |Gamma| = 0.500000       PASS
  S01 Pi VSWR minimum lands on 2.4 GHz and is < 1.01       argmin 2.400 GHz, VSWR_min = 1.000000          PASS
  S02 VSWR rises monotonically away from design (L)       VSWR(2.0) = 1.153, VSWR(2.4) = 1.00e+00, VSWR(2.8) = 1.160 PASS
  S03 physical L/C laws off-center ...                     X_L(2f0) = 20.0, X_C(2f0) = -5.0, ...          PASS

13/13 checks passed
exit code 0
```

Figure: `docs/img/vswr_curves.png` (VSWR vs frequency 2.0-2.8 GHz for L/Pi/T matches and the bare load).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_matcher.py .........                                                  [100%]

============================== 9 passed in 0.01s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   L absorbs X_L with wrong sign        caught      failing: L01, L03, V01
  M2   L shunt B = q/R_L                    caught      failing: L01, L03, V01
  M3   Pi u sign flipped                    caught      failing: P01, P03, V01
  M4   Pi drops load susceptance            caught      failing: P01, V01
  M5   T shunt missing q2 term              caught      failing: T01, V01
  M6   T ignores X_L                        caught      failing: T01, T02, V01
  M7   VSWR formula inverted                caught      failing: V02, S01, S02
  M8   L/C frequency law swapped            caught      failing: S03

8/8 mutants caught
exit code 0
```

## Layout

```
matcher/                   matcher.py (solve_l/pi/t, z_in evaluators, L/C laws, VSWR, Network)
main.py                    13-check validation script + figure
tests/                     9 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
