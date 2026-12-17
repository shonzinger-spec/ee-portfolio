# 91 - IEC 61131-3 Structured Text factory conveyor sorter (virtual PLC scan)

## In plain words

**How does a conveyor divert one item without reacting twice to a flickering sensor?**

1. The controller waits for the optical signal to stay stable before accepting an item. This filters out short transitions.
2. A sequence of timed states extends the gate, keeps it out long enough to divert the item and then retracts it.
3. Follow one accepted detection through the solenoid trace. A single item should produce a complete gate cycle even if the raw sensor flickers.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#91)**

The sensor and actuator light up with their logic levels. The diverter moves when the solenoid switches.

[![Conveyor sorting · Optical sensor and Solenoid · Time (s)](../docs/motion/91.gif)](https://shonzinger-spec.github.io/ee-portfolio/#91)

## Simulation output

![Sorter timeline](docs/img/sorter_timeline.png)

## Design and test details

- **What it is:** a complete Structured Text (ST) automation program conforming to the industrial IEC 61131-3 shape - `FUNCTION_BLOCK` / `PROGRAM` units, `VAR_INPUT`/`VAR_OUTPUT`/`VAR` sections, `TON` timers, `IF/ELSIF/ELSE`, time literals like `T#50MS` - for a high-speed sorting conveyor with four optical proximity sensors and three pneumatic sorting gates. Because no PLC exists here, the project also contains a small ST interpreter that parses and executes the program cycle by cycle (1 ms scan) against a virtual conveyor with a piston model, so the logic is genuinely exercised, not just eyeballed.
- **Why it matters:** conveyor sorters live or die on three details that are easy to get wrong in code: optical sensors flicker, so a raw edge fires phantom sorts (fixed with a symmetric 50 ms debounce); a pneumatic cylinder can fail to extend, so the solenoid command alone proves nothing (fixed with a 200 ms extend-confirmation timeout that latches a jam); and a jam must stop the belt and force the gates safe, not just raise a flag. The SCADA recipe arrives as a bit pattern (`gate_pattern`, bit i = divert the next item at gate i), which only works if `AND` on INTs is bitwise, as IEC 61131-3 defines.
- **What was done:** `sorter.st` implements `DebounceFB` (set/reset latch on two TONs), `GateFB` (4-state machine: idle → extending → extended → retracting, with fault latch and reset), and `SorterMain` (per-gate divert bits, jam OR-logic, belt/gate interlock, edge-detected bin and pass counters). `st_runtime/` is a lexer + parser + cycle evaluator for the ST subset (BOOL/INT/TIME, expressions, FB instances with persistent per-instance state, native TON), which refuses anything outside the subset with a line-numbered `ParseError`. `sim.py` drives scripted scenarios through a 1 ms scan with a 10 ms piston actuation delay. Verification follows the repo pattern: a 14-check validation script, 26 pytest tests, and 8 mutants of the ST program/runtime that the checks must catch.
- **Headline result:** all **14/14** checks pass - flicker of 3 x 20 ms is rejected while a stable block passes with a measured **50 ms** rise and **50 ms** fall latency, pattern 7 diverts one item per gate (bins 1/1/1), a failed limit switch latches the jam **199 ms** after the solenoid energises and the interlock stops the belt and forces all solenoids off, `jam_reset` clears and restarts, an item parked at the end sensor jams at exactly the **3000 ms** timeout (not at 2.9 s), and the pass counter counts each item exactly once (3 items -> 3). **26/26** tests and **8/8** negative-gate mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation. The ST program targets the IEC 61131-3 language shape, but no PLC, conveyor, sensor or pneumatics exist here, no hardware was programmed, and nothing is a claim about a real product, deployment or standard certification.

| Item | Value |
|---|---|
| ST program | `sorter.st` (5.4 kB): `DebounceFB`, `GateFB`, `PROGRAM SorterMain`; 18 SCADA-facing inputs/outputs |
| Runtime | `st_runtime/`: lexer, parser, cycle evaluator; 1 ms scan; native `TON`; bitwise AND/OR/XOR on INT, logical on BOOL; line-numbered `ParseError` for anything outside the subset |
| Debounce | symmetric set/reset latch, 50 ms window: 3 x 20 ms flicker rejected; measured rise 50.0 ms, fall 50.0 ms |
| Gates | 4-state machine per gate; solenoid latches on item+divert, retracts when the item passes; bin counted on the divert edge |
| Jam / interlock | extend-confirm timeout 200 ms (measured 199 ms) OR parked-item 3000 ms; latch stops the belt and forces all solenoids FALSE; `jam_reset` clears |
| Counters | `bin1..3_count`, `pass_count` edge-detected: 1 item = 1 count, no double count while held |
| Determinism | no randomness anywhere; every scenario scripted |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or PLC is needed.

```
pip install -r requirements.txt
python3 main.py                  # 14 checks, metrics, figure in docs/img/  (~3 s)
python3 -m pytest                # 26 unit and scenario tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the program  (~20 s)
```

The ST program on its own (it is plain text; paste it into any IEC 61131-3 environment to read it):

```
sorter.st                        # DebounceFB + GateFB + SorterMain
```

The interpreter library on its own:

```python
from st_runtime import load_st
it = load_st(open("sorter.st").read(), dt=0.001)   # 1 ms cycle
it.set_variable("gate_pattern", 1)                 # divert next item at gate 1
it.set_variable("s1_raw", True)                    # item at gate 1
for _ in range(300):
    it.run_cycle()
print(it.get_variable("gate1_sol"), it.get_variable("conveyor_run"))
```

## Engineering why

Two design decisions carry the project. The first is the symmetric debounce: a naive "rise after 50 ms of high" filter still falls on the first low glitch, so `DebounceFB` is a set/reset latch - `IF t_rise.Q THEN out := TRUE` / `IF t_fall.Q THEN out := FALSE` - giving a measured 50 ms latency in both directions, which D02/D03 pin down and mutant M1 (window zeroed) proves is load-bearing. The second is the gate state machine with confirmation: energising the solenoid is a command, not a fact, so `GateFB` only leaves the extending state on the piston's limit switch and latches `gate_fault` after the 200 ms TON otherwise; the program-level interlock then forces the belt and all solenoids safe, and M2/M3 remove exactly those two layers. The subtle language point is that `gate_pattern AND 2` must be bitwise (IEC 61131-3 defines AND/OR/XOR as bitwise on integers), which the interpreter implements distinctly from BOOL logicals - mutant M6 reads the wrong bit and S03 catches the missing bin.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  D01 3 x 20 ms flicker pulses rejected                    d1.out_bit = False after flicker               PASS
  D02 stable 80 ms block passes, rise latency ~50 ms       rise after 50.0 ms                             PASS
  D03 release after ~50 ms stable low, fall latency ~50 ms fall after 50.0 ms                             PASS
  S01 gate 1 latches solenoid on item+divert, then retracts and counts the bin solenoid latched=True, bin1=1, jam=False, run=True PASS
  S03 pattern 7 diverts one item per gate                  bins=(1,1,1)                                   PASS
  J01 missing extend feedback latches a jam in ~200 ms and the interlock stops the belt and forces gates safe jam after 199 ms, run=False, sols=(False,False,False) PASS
  J02 jam_reset clears the latch and restarts the belt     jam=False, run=True                            PASS
  J03 parked item jams after the 3000 ms timeout, not before jam at 2.9 s=False, at 3.1 s=True              PASS
  N02 three items through the end sensor count 3           pass_count=3                                   PASS

14/14 checks passed
exit code 0
```

Figure: `docs/img/sorter_timeline.png` - one virtual run showing the item signal, solenoid, limit switch, belt and jam latch over time.

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_interpreter.py ..............                                   [ 52%]
tests/test_scenarios.py ............                                     [100%]

============================== 26 passed in 2.30s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) - each mutant breaks exactly one safeguard of `sorter.st` or the runtime and must make at least one check FAIL:

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   debounce window zeroed                       caught      failing: D02, D03, S02
  M2   gate confirm timeout zeroed                  caught      failing: S01, S03, J01
  M3   jam interlock removed                        caught      failing: J01, J03
  M4   jam reset ignored                            caught      failing: J02
  M5   parked-item jam timeout removed              caught      failing: J03
  M6   pattern bit extraction wrong                 caught      failing: S03
  M7   pass counter edge guard removed              caught      failing: N01, N02
  M8   lexer accepts illegal characters             caught      failing: C03

8/8 mutants caught
exit code 0
```

## Layout

```
sorter.st                  the IEC 61131-3 program (the artifact)
st_runtime/                lexer / parser / cycle evaluator for the ST subset
sim.py                     virtual conveyor harness (1 ms scan, piston model)
main.py                    14-check validation script + timeline figure
tests/                     26 pytest tests (interpreter units + scenarios)
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
