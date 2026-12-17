# 67 - ATS out-of-phase sync transfer logic (embedded C template, host harness)

## In plain words

**How does a transfer controller know when two electricity sources are aligned?**

1. The controller samples the utility and generator voltages and estimates the instants when each waveform crosses zero.
2. The time between crossings gives frequency. The offset between corresponding crossings gives the relative position of the two waves in their cycles.
3. Watch the permission signal as the waves drift apart. Matching voltage magnitudes alone cannot tell the controller whether the sources are aligned.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#67)**

[![Transfer switch synchronization · Utility and Generator · Time (ms)](../docs/motion/67.gif)](https://shonzinger-spec.github.io/ee-portfolio/#67)

## Simulation output

![Ats transfer](docs/img/ats_transfer.png)

## Design and test details

- **What it is:** an embedded **C control template for a data-center Automatic Transfer Switch (ATS)** safety logic. It samples two independent voltage wave streams — an active utility grid and an idling backup generator — runs **zero-crossing detection with linear interpolation**, estimates each channel's **frequency** and the **phase angle difference** between them, and implements the **interlock**: an open-transition transfer command is allowed only when both sources are synced (frequency in band, |Δφ| ≤ 15°, voltage in window); otherwise it is **blocked** and the utility contactor stays closed. Allowed transfers execute **break-before-make** with a 5 ms dead time, so the two sources are never paralleled.
- **Why it matters:** closing onto an out-of-phase source can destroy upstream distribution assets (huge circulating current at the moment of paralleling). The phase-matching check, the frequency/voltage windows, the dead time, and the never-both-closed sequencing are each load-bearing — break any one and a bad transfer either goes through or the contactors overlap.
- **What was done:** `firmware/ats.h` / `firmware/ats.c` (hardware-abstracted template; `ats_hw_commit()` is the only MCU touch point), `test_host/host_main.c` (clang host harness driving deterministic sine scenarios). Verified the usual way: a 16-check validation script, 6 pytest tests, and 8 source mutants of the firmware that the checks must catch.
- **Headline result:** all **16/16** checks pass - 14/14 rising zero-crossings found with max time error 1e-4 samples; frequency estimates 59.9700 Hz vs injected 59.97; phase estimate −29.9999° for a +30° generator lead (signed convention pinned); in-phase → ALLOW, 120°/20° → BLOCK(PHASE), 10° → ALLOW, 65 Hz gen → BLOCK(FREQ), 0.8 pu → BLOCK(VOLT), request before sync → BLOCK(NO_SYNC); allowed transfer runs UTILITY → OPEN(40 samples) → GEN with zero overlap ticks; blocked transfer never closes the generator. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

The firmware is a template compiled for the host with clang. No MCU was run, no ATS hardware was exercised, and no safety-compliance claim is made.

| Item | Value |
|---|---|
| Template | C11, `-Wall -Wextra -Werror`, `ats_hw_commit()` hardware abstraction |
| Sampling | 8 kHz ADC, two channels, rising ZC + linear interpolation |
| Sync window | 58–62 Hz, \|Δφ\| ≤ 15°, 0.90–1.10 pu (1 pu = 325 V peak) |
| Transfer | break-before-make, dead time 40 samples (5 ms), never both closed |
| Scenarios | 8 deterministic two-source cases (in-phase, 10/20/30/120°, 65 Hz, 0.8 pu, early request) |
| Determinism | fixed sine scenarios, no randomness |

## Quick start

Python 3 + clang (numpy/matplotlib/pytest for checks and tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # compiles firmware with clang, 16 checks, figure  (~2 s)
python3 -m pytest                # 6 tests (rebuilds the harness in a temp dir)  (~1 s)
python3 tools/negative_gate.py   # 8 firmware mutants the checks must catch  (~15 s)
```

## Engineering why

The measurement chain is pinned first (Z01/Z02 crossings and interpolation, F01 frequency, P01 signed phase, P02 amplitude), then the interlock decisions (I01–I06, one per block reason plus both threshold edges), then the sequencing safety (T01 order, T02 no overlap, T03 dead time, T04 blocked transfer keeps utility closed). Mutants attack exactly one line each: inverted phase comparison, flipped phase sign, widened frequency band, zero dead time, make-before-break, falling-edge detection, no interpolation, widened voltage window.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is a host-compiled template simulation; no MCU or ATS hardware was involved.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pytest 9.0.2, Apple clang 21.0.0
...
  G01 CFG line fs/nominal/max-phase/dead-time      (8000, 60, 15, 40)            PASS
  Z01 rising zero-crossings on utility             14 detected, 14 expected      PASS
  Z02 interpolated crossing times < 0.2 sample    max err 0.0001 samples        PASS
  F01 frequency within 0.05 Hz of 59.97           59.9700 / 59.9700 Hz          PASS
  P01 phase within 0.5 deg of -30 (gen +30 lead)  est -29.9999 deg              PASS
  P02 amplitude within 1% of 1.0 pu               0.99993 pu                    PASS
  I01 in-phase request ALLOWed                     CMD ALLOW OK                  PASS
  I02 120 deg out-of-phase BLOCKed                 CMD BLOCK PHASE               PASS
  I03 threshold edges 20 BLOCK / 10 ALLOW          20->PHASE, 10->ALLOW          PASS
  I04 generator 65 Hz BLOCKed                      CMD BLOCK FREQ                PASS
  I05 utility 0.8 pu BLOCKed                       CMD BLOCK VOLT                PASS
  I06 request before sync BLOCKed                  CMD BLOCK NO_SYNC             PASS
  T01 sequence UTILITY -> OPEN -> GEN              OPEN@1000, GEN@1040           PASS
  T02 contactors never closed together             0 overlap ticks               PASS
  T03 OPEN lasts >= 40 samples                     40 samples                    PASS
  T04 BLOCKed: utility closed, gen never closes    1000 ticks after request      PASS

16/16 checks passed
exit code 0
```

Figure: `docs/img/ats_transfer.png` (utility vs generator waveforms; contactor state machine for an allowed transfer vs a blocked 120° one).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_firmware.py ......                                                  [100%]

============================== 6 passed in 0.47s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ..., Apple clang 21.0.0
baseline: all checks pass
  M1   phase limit comparison inverted          caught      failing: I01, I02, I03, I05, T01, T03, T04
  M2   phase sign flipped                       caught      failing: P01
  M3   frequency band widened to 40-70 Hz       caught      failing: I04
  M4   dead time set to zero                    caught      failing: G01, T03
  M5   make-before-break (skip OPEN state)      caught      failing: T01, T03
  M6   zero-crossing on falling edge             caught      failing: Z01, Z02, P01, I01, I03, I05, T01, T03
  M7   crossing interpolation removed           caught      failing: Z02, F01
  M8   voltage window low bound widened         caught      failing: I05

8/8 mutants caught
exit code 0
```

## Layout

```
firmware/                  ats.h, ats.c (ZC detect, phase/freq/amp, interlock, BBM machine)
test_host/                 host_main.c (clang harness, scenario trace printer)
main.py                    compiles + runs 8 scenarios, 16 checks, figure
tests/                     6 pytest tests (rebuild harness in temp dir)
tools/negative_gate.py     8 source mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
