# LFSR hardware self-test

## In plain words

**How can a circuit generate a repeatable test pattern with only a few gates?**

1. Start a shift register from a known seed and feed selected bits back through XOR gates.
2. Check its first 64 outputs against a separate reference and measure bit balance over longer runs.
3. Switch register widths and compare the sequences. Only the 16-bit case is exhaustively cycled.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#49)** · [Run data](../docs/data/49.json)

[![LFSR hardware self-test](../docs/motion/49.gif)](https://shonzinger.com/lab/#49)

## Design notes

- **What it is:** a **synthesizable Verilog** Fibonacci LFSR (`rtl/lfsr.v`) with **primitive feedback polynomials for selectable 16-, 32-, and 64-bit** registers — `x^16+x^14+x^13+x^11+1`, `x^32+x^22+x^2+x+1`, `x^64+x^63+x^61+x^60+1` — each giving a **maximal-length sequence** of 2^W−1. An **inline Icarus testbench** (`tb/tb_lfsr.v`) runs the full 16-bit cycle and 10^6 cycles for 32/64, reporting period, output-bit balance, an 8-bit state histogram, a golden word, and zero-state detection; `main.py` compiles/runs the sim and checks it against an independent Python model.
- **Why it matters:** for BIST the sequence must be maximal (period 2^W−1), balanced, and cover every nonzero state exactly once per period; the tap positions define all of that. A wrong tap, inverted feedback, or reversed shift silently breaks the randomness.
- **What was done:** `rtl/lfsr.v` + `tb/tb_lfsr.v` + `main.py` (iverilog/vvp flow, Python golden model, 13 checks). Verified the usual way: 13 validation checks, 4 pytest tests, and 8 RTL mutants (one broken line each in a temp copy, rebuilt and re-run) that the checks must catch.
- **Headline result:** all **13/13** checks pass - **16-bit period exactly 65535 = 2^16−1** (maximal), 8-bit histogram bins 255..256 (every nonzero state once), output ones exactly 32768/65535 over the full period; 32/64-bit balance over 10^6 bits within 5σ (dev 455 and 309); first-64-bit golden words match the independent Python model for all three widths; no zero state ever; different seeds give different sequences; re-runs bitwise identical. **4/4** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py` (needs `iverilog`/`vvp` on PATH)

Educational synthesizable RTL verified with Icarus Verilog only — not synthesis/timing verified, and not a vetted cryptographic PRNG. Deterministic (fixed seeds).

| Item | Value |
|---|---|
| Polynomials | 16: x^16+x^14+x^13+x^11+1; 32: x^32+x^22+x^2+x+1; 64: x^64+x^63+x^61+x^60+1 |
| 16-bit proof | full cycle: period 65535, histogram 255..256, ones 32768/65535, zero never |
| 32/64-bit | 10^6 cycles: balance dev 455 / 309 (5σ = 2500), zero never, golden match |
| Golden words (all-ones seed) | 16: `fffe0036079ed6c9`, 32: `fffffffe db6db0c2`, 64: `fffffffffffffffe` — all match the Python model |
| Flow | `iverilog -g2012` + `vvp`, parameter overrides `-Ptb_lfsr.WIDTH/SEED` |
| Determinism | fixed seeds, bitwise reproducible |

## Quick start

Python 3 with numpy/matplotlib (pytest for tests) plus Icarus Verilog on PATH. No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 13 checks, builds+runs iverilog sims, figure  (~20 s)
python3 -m pytest                # 4 tests (16-bit full + 32-bit sims)  (~6 s)
python3 tools/negative_gate.py   # the checks against 8 one-line-broken RTL mutants  (~2 min)
```

Manual RTL run:

```
iverilog -g2012 -o sim16 -Ptb_lfsr.WIDTH=16 tb/tb_lfsr.v rtl/lfsr.v && vvp sim16
```

## Engineering why

Maximality is proven directly for 16 bits (full period) and pinned for all widths by golden words against an independent Python model (S02w16/32/64), plus balance (S01a/b) and zero-state checks (S03). Uniformity over the whole 16-bit period is checked via the 8-bit histogram (G02). Seed sensitivity (S04) and determinism (D01) close the loop. Mutants break one line each: wrong/dropped taps per width, inverted feedback, reversed shift, seed off-by-one on load, LSB output, ignored load.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS, Icarus Verilog 11.0).

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pytest 9.0.2, Icarus Verilog 11.0 (iverilog/vvp)
...
  G01 16-bit period = 2^16-1 (maximal)          PERIOD 65535                       PASS
  G02 8-bit histogram 255..256                  BINMIN 255 BINMAX 256             PASS
  S03 zero state never (16-bit full cycle)      ZERO 0                            PASS
  S01a 16-bit ones = 32768/65535                ONES 32768                        PASS
  S01b32 32-bit balance within 5 sigma          dev 455.0                         PASS
  S03b32 zero never in 1e6                      ZERO 0                            PASS
  S01b64 64-bit balance within 5 sigma          dev 309.0                         PASS
  S03b64 zero never in 1e6                      ZERO 0                            PASS
  S02w16/32/64 golden = Python model            all match                         PASS
  S04 different seed -> different sequence      24691ba6... != fffe0036...        PASS
  D01 re-run bitwise identical                  GOLD match                        PASS

13/13 checks passed
exit code 0
```

Figure: `docs/img/lfsr_balance.png` (output-bit imbalance per width).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_lfsr.py ....                                                   [100%]

============================== 4 passed in 5.15s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) — each mutant breaks one line of a temp copy of `rtl/lfsr.v`, rebuilt with iverilog and re-run:

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   16-bit tap wrong (s[10]->s[9])           caught      failing: G01, G02, S01a, S02w16
  M2   32-bit tap dropped                       caught      failing: S01b32, S02w32
  M3   64-bit tap dropped (locks at all-ones)   caught      failing: S01b64, S02w64
  M4   feedback inverted (16-bit)               caught      failing: G01, G02, S03, S01a, S02w16
  M5   shift direction reversed                 caught      failing: G01, G02, S03, S01a, S01b64, S02w16, S02w32, S02w64
  M6   load seed off by one                     caught      failing: G01, S02w16, S02w32, S02w64
  M7   output bit = LSB instead of MSB          caught      failing: S02w16, S02w32, S02w64
  M8   load ignored (seed never applied)        caught      failing: S04

8/8 mutants caught
exit code 0
```

## Layout

```
rtl/lfsr.v                 parameterized Fibonacci LFSR (16/32/64, primitive polys)
tb/tb_lfsr.v               inline testbench (period, histogram, balance, golden, zero)
main.py                    13-check driver: iverilog build + vvp run + Python golden model
tests/                     4 pytest tests around the sim flow
tools/negative_gate.py     8 one-line RTL mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
