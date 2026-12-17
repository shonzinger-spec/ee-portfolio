# 79 - Quadcopter ESC active-freewheeling firmware template (C)

## In plain words

**Where does motor current go between switching pulses?**

1. Motor windings store energy, so their current continues when a drive pulse ends. The simulation compares two paths for that current.
2. One path uses a transistor’s built-in diode. The other turns on a transistor after a short delay to provide a lower-resistance path.
3. Compare current during the off interval and the estimated losses. Similar current traces can still correspond to different heating.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#79)**

Module indicators compare the active and body-diode currents across timer ticks.

[![ESC freewheeling · Active and Body diode · Timer-tick](../docs/motion/79.gif)](https://shonzinger-spec.github.io/ee-portfolio/#79)

## Simulation output

![Esc gates ripple](docs/img/esc_gates_ripple.png)

## Design and test details

- **What it is:** an embedded motor-control firmware **template in C** for a high-performance quadcopter ESC: six-step three-phase commutation driven by a high-speed PWM on hardware timers (100 timer ticks per 24 kHz period), with **active freewheeling (synchronous rectification)** - during every off-cycle the complementary low-side MOSFET of the driven leg is turned on so the inductive phase current recirculates through the FET channel instead of the body diode. A BRAKE mode shorts all three phases through the low-side FETs for active braking; a dead time is inserted on both edges of every leg.
- **Why it matters:** in a quad ESC the freewheel path decides both efficiency and braking response. Letting the body diode conduct wastes I·Vd (~10.8 W here) and heats the FET; turning the complementary MOSFET on during the off-cycle recirculates the current through R_ds_on (~1.2 W) - about 9x less conduction loss - and gives crisp braking. But the complementary switch must never overlap with the high-side: the dead time on both edges is what prevents shoot-through.
- **What was done:** `firmware/esc.h` / `firmware/esc.c` - commutation table, sector mapping, per-tick gate resolution with dead time on both edges, RUN/COAST/BRAKE modes, and a single hardware hook `esc_hw_commit()` (on a target: TIMx->CCR + gate GPIO; in the host harness: no-op). `test_host/host_main.c` compiles the unmodified firmware with clang and prints a machine-readable gate trace. Verified the usual way: a 10-check driver (`main.py`, which also runs an Euler phase-current sim), 9 pytest tests, and 8 source mutants that the checks must catch.
- **Headline result:** all **10/10** checks pass - 6 distinct commutation steps in the correct cyclic order (hi 0,0,1,1,2,2 / lo 1,2,2,0,0,1), sector s -> step s; zero shoot-through in 300 traced ticks; dead time exactly 4 ticks on both hi->lo and lo->hi edges; at 50% duty, all 46 off-cycle ticks past dead time have the complementary low-side FET on with the freewheel flag set; on-ticks track duty exactly (0/25/50/75/100%); BRAKE holds all low-sides on with all high-sides off; freewheel conduction loss FET 1.19 W vs body diode 10.79 W (ratio 0.110). **9/9** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

This is a firmware **template** compiled and exercised on the host against a mock timer harness. No MCU, MOSFET bridge or motor was involved, and nothing here is a claim about a real ESC product, its thermal safety, or any compliance.

| Item | Value |
|---|---|
| Firmware (template) | 6-step commutation, 24 kHz PWM (100 ticks/period), dead time 4 ticks both edges, RUN/COAST/BRAKE |
| Gate safety | 0 shoot-through in 300 ticks; dead-time gap exactly 4 on hi->lo @t49/@t149 and lo->hi @t99 |
| Active freewheeling | 46/46 off-cycle ticks (past dead time) freewheel through the low-side FET at 50% duty |
| Duty | on-ticks = 0/25/50/75/100 for 0/25/50/75/100% |
| Brake | all hi off, all lo on, fw=1, all 100 ticks |
| Conduction loss (sim) | FET freewheel 1.19 W vs body diode 10.79 W (ratio 0.110); plant: 24 V, 50 mohm, 30 uH, Rds_on 5 mohm, Vd 0.7 V |
| Determinism | fixed trace + Euler sim, no randomness |

## Quick start

Python 3 with numpy/scipy/matplotlib/pytest, plus clang for the C harness. No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # compiles firmware with clang, 10 checks, figure  (~2 s)
python3 -m pytest                # 9 host tests  (~1 s)
python3 tools/negative_gate.py   # rebuilds 8 broken firmware variants, checks must fail  (~10 s)
```

The firmware on its own (host build):

```
clang -std=c11 -Wall -Wextra -Werror -O2 -I firmware \
      firmware/esc.c test_host/host_main.c -o host_esc && ./host_esc
```

## Engineering why

The gate-resolution block in `esc_update()` is the load-bearing part: desired hi/lo per leg are combined with a per-leg dead-time counter that forces both FETs off for `ESC_DEAD_TICKS` on *either* transition edge, plus a shoot-through guard (never both on). C02/C03 verify this over the whole trace, including the period-wrap lo->hi edge (the harness traces two periods so that edge appears). Active freewheeling is verified structurally (C04: every off-cycle tick past dead time has the complementary low-side on and the flag set) and electrically (C08: an Euler current sim shows I²Rds_on loss at 11% of the body-diode I·Vd loss). Mutants M1/M8 attack the freewheel path, M2/M3 the dead time, M4 the commutation order, M5/M7 the mode logic, M6 the duty - each is caught by failing checks.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS, Apple clang 21.0.0). Everything is a host-compiled template + simulation; no hardware was run.

### Validation driver (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, ..., Apple clang 21.0.0
...
  G01 timer config: 100 ticks/PWM period, 4 dead ticks     CFG 100 4                                      PASS
  C01 table: 6 distinct steps, each one +1 / one -1 / one 0 6 rows, distinct=6                             PASS
  C07 sector s maps to step s for s = 0..5                 0->0 1->1 2->2 3->3 4->4 5->5                  PASS
  C09 six-step order ...                                   hi=[0, 0, 1, 1, 2, 2] lo=[1, 2, 2, 0, 0, 1]    PASS
  C02 no shoot-through ...                                 violations: 0 in RUN, 0 in BRAKE               PASS
  C03 dead time >= 4 ticks on BOTH edges ...               hi->lo leg0 @t49: gap 4; lo->hi leg0 @t99: gap 4; hi->lo leg0 @t149: gap 4 PASS
  C04 active freewheeling during off-cycle ...             off ticks 50, fw 46, lo-on 46 (dead 4)         PASS
  C05 high-side on-ticks track duty pct ...                0%->0, 25%->25, 50%->50, 75%->75, 100%->100    PASS
  C06 BRAKE: all high-sides off, all low-sides on ...      100 ticks, first: hi=(0,0,0) lo=(1,1,1) fw=1  PASS
  C08 freewheel conduction loss FET < 30% of diode ...     FET 1.189 W vs diode 10.794 W (ratio 0.110)    PASS

10/10 checks passed
exit code 0
```

Figure: `docs/img/esc_gates_ripple.png` (gate pattern over one PWM period + simulated phase current with FET vs diode freewheeling).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_firmware.py .........                                                  [100%]

============================== 9 passed in 0.83s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) - each mutant rewrites one line of a firmware copy, rebuilds, re-runs all checks:

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   freewheel flag forced off                    caught      failing: C04, C06
  M2   dead time set to zero                        caught      failing: G01
  M3   dead time only on hi->lo edge                caught      failing: C03
  M4   commutation table rows swapped               caught      failing: C09
  M5   brake drives high-sides instead of low-sides caught      failing: C06
  M6   PWM duty inverted                            caught      failing: C04, C05, C08
  M7   mode ignored (always RUN)                    caught      failing: C06
  M8   complementary low-side not driven during off-cycle caught  failing: C04

8/8 mutants caught
exit code 0
```

## Layout

```
firmware/                  esc.h, esc.c - commutation + gate resolution + modes (hardware via esc_hw_commit)
test_host/                 host_main.c - clang-compiled harness printing the gate trace
main.py                    compiles + runs harness, 10 checks, Euler current sim, figure
tests/                     9 pytest host tests
tools/negative_gate.py     8 firmware mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
