# Active balancing in a 100-cell pack

## In plain words

**Can energy redistribution bring a series string closer to a common voltage?**

1. Start 100 cells at slightly different charge levels.
2. Move energy between cells and account for conversion losses as the voltage spread narrows.
3. Compare each cell before and after balancing, then check the energy balance in the report.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#51)** · [Run data](../docs/data/51.json)

[![Active balancing in a 100-cell pack](../docs/motion/51.gif)](https://shonzinger.com/lab/#51)

Each cylinder is a cell. Color shows initial voltage and the inner cap shows balanced voltage. The raised cell is selected.

## Design notes

- **What it is:** a dynamic circuit simulation of **active cell balancing** for a **100-cell series EV pack**. Cells start with a seeded random manufacturing mismatch (σ = 50 mV around 3.7 V). A **matrix-switching control state machine** runs every iteration: it finds the highest- and lowest-voltage cells and **moves charge from the highest to the lowest** (`dq = α·C_cell·(V_hi−V_lo)`, receiver gains `η·dq`, η = 0.9 flyback/switched-cap efficiency) — the switched-capacitor / bi-directional flyback topology abstracted as energy moves. A **passive bleed** baseline (dissipate the top cell toward nominal) is simulated for comparison.
- **Why it matters:** active balancing moves energy to where it's needed (mean voltage is preserved, only transfer losses are lost); passive bleed throws energy away and can never lift the low cells, so it floors at a spread it can't fix. The argmax/argmin selection, the dq sign and magnitude, the efficiency placement, and energy monotonicity are each load-bearing.
- **What was done:** `bal/model.py` (seeded initial distribution, one-step state machine, active/passive runs, pack energy). Verified the usual way: a 12-check validation script, 5 pytest tests, and 9 mutants of the model that the checks must catch.
- **Headline result:** all **12/12** checks pass - initial spread 204.6 mV (min 3.6024 / max 3.8071, pinned to the seed); the state machine picks donor=argmax, receiver=argmin with exact `dq`; single-transfer energy change matches the analytic formula (−0.297104) and is negative; **active balancing reaches the 5 mV target in 2943 iterations**, spread and pack energy non-increasing throughout, mean drift only 1.6 mV; at 200 iterations active spread 71.1 mV vs passive 135.9 mV, and active retains more energy (34173 vs 34143); passive alone never reaches 5 mV (floors at 97.6 mV after 20000). **5/5** tests, **9/9** mutants caught.
- **Try it:** `python3 main.py`

Disclosed simulated cells (50 Ah, 3.7 V nominal). No battery hardware, no BMS/pack product claim. Deterministic (seeded RNG).

| Item | Value |
|---|---|
| Pack (simulated) | 100S × 50 Ah, v0 3.7 V, σ 50 mV, seed 42, clipped [3.3, 4.1] |
| Initial spread | 204.6 mV (3.6024–3.8071 V) |
| Active rule | dq = 0.02·C·(V_hi−V_lo) per iteration, η = 0.90 to receiver |
| Result | 5 mV target in 2943 iters; spread 204.6→4.98 mV; E 34182→34150; mean drift 1.6 mV |
| vs passive | at 200 iters: 71.1 mV vs 135.9 mV, E 34173 vs 34143; passive floors at 97.6 mV |
| Determinism | seeded RNG, bitwise reproducible |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 12 checks, metrics, figure in docs/img/  (<1 s)
python3 -m pytest                # 5 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 9 broken model versions  (<1 s)
```

The library on its own:

```python
from bal import Params, run_active
v, iters, _e, _s = run_active(Params(), record=True)
print(f"spread { (v.max()-v.min())*1e3:.1f} mV after {iters} iterations")
```

## Engineering why

The initial distribution is pinned to the seed (G01/D01). The state machine is pinned on a scripted 4-cell case: correct argmax/argmin, exact dq, exact per-cell updates and spread shrink factor (S01/S02), plus the single-transfer energy delta against its closed form (E01). Full runs are pinned by convergence within max_iter, monotone spread, monotone energy, bounded mean drift (C01–C04), and the active-vs-passive comparisons at equal iterations and over the full run (X01–X03). Mutants attack the donor/receiver choice, the dq sign, η > 1, α = 0, misplaced η, passive-as-active, the seed, charge-creating passive bleed, and the energy formula.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS). Everything is a seeded deterministic simulation on disclosed values.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 100 cells, spread pinned to seed                  3.6024/3.8071, 204.6 mV  PASS
  D01 determinism (same seed)                           bitwise equal            PASS
  S01 argmax donor / argmin receiver, dq formula        i 1, j 3, dq 0.4000 Ah   PASS
  S02 dV / eta*dV updates, spread factor                0.384800 V               PASS
  E01 energy delta matches formula, negative            -0.297104 vs -0.297104   PASS
  C01 active reaches 5 mV within max_iter               2943 iters, 4.98 mV      PASS
  C02 spread non-increasing                             204.6 -> 4.98 mV         PASS
  C03 pack energy non-increasing                        34182.2 -> 34149.7       PASS
  C04 mean drift < 5 mV                                 3.6975 -> 3.6959 V       PASS
  X01 active < passive spread at 200 iters              71.1 < 135.9 mV          PASS
  X02 passive alone never reaches 5 mV                  floors at 97.6 mV        PASS
  X03 active retains more energy at 200 iters           34173.1 > 34142.8        PASS

12/12 checks passed
exit code 0
```

Figure: `docs/img/active_balancing.png` (initial vs final cell histogram; spread vs iteration on log scale with the 5 mV target).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_bal.py .....                                                   [100%]

============================== 5 passed in 0.24s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   donor/receiver swapped                   caught      failing: S01, S02, E01, C01, C02, C03, C04, X01
  M2   dq sign flipped (lo -> hi)               caught      failing: S01, S02, E01, C01, X01
  M3   eta = 1.5 (energy created)               caught      failing: E01, C03, C04
  M4   alpha = 0 (no transfer)                  caught      failing: E01, C01, X01
  M5   eta applied to donor not receiver        caught      failing: S02, E01, C03
  M6   passive bleed used as active             caught      failing: S01, S02, E01, C01, C04, X01, X03
  M7   different seed                           caught      failing: G01
  M8   passive also charges min cell            caught      failing: X03
  M9   energy formula missing V^2               caught      failing: E01

9/9 mutants caught
exit code 0
```

## Layout

```
bal/                       model.py (seeded cells, state machine step, active/passive runs, energy)
main.py                    12-check validation script + figure
tests/                     5 pytest unit tests
tools/negative_gate.py     9 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
