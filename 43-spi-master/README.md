# Programmable SPI master

## In plain words

**How does a serial controller keep both devices on the same clock edge?**

1. Send five known bytes with different clock polarities, phases and divider settings.
2. Inject return-path jitter and check received bytes against transmitted data in the RTL testbench.
3. Compare transfer duration with the divider prediction and check the end-of-transfer pulse.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#43)** · [Run data](../docs/data/43.json)

[![Programmable SPI master](../docs/motion/43.gif)](https://shonzinger.com/lab/#43)

## Design notes

- **What it is:** a **synthesizable Verilog** SPI master controller (`rtl/spi_master.v`) with **runtime-programmable configuration**: **CPOL** (idle clock level) and **CPHA** (which edge samples) inputs plus a clock **prescaler** (`div`). An explicit **FSM** (IDLE → RUN → FIN) drives **chip select** (`ss_n`), generates 8 sclk clocks per transfer, and runs a **bit-serial shift loop** (MSB first) for mosi/miso on the CPHA-correct edge. The testbench (`tb/tb_spi.v`) embeds a behavioral slave whose miso line carries a **per-transfer random transmission delay (jitter)** and loopbacks the same byte, verifying **data integrity** in all four modes.
- **Why it matters:** CPOL/CPHA decide which clock edge samples vs changes data; getting the edge polarity wrong silently corrupts every byte. The FSM must assert ss_n for exactly 8 clocks, return sclk to the CPOL idle level, and pulse `done` exactly once. Jitter on miso verifies the sampling edge has proper setup margin.
- **What was done:** `rtl/spi_master.v` + `tb/tb_spi.v` + `main.py` (iverilog/vvp flow, 7 checks). Verified the usual way: 7 validation checks, 3 pytest tests, and 8 RTL mutants (one broken line each in a temp copy, rebuilt and re-run) that the checks must catch.
- **Headline result:** all **7/7** checks pass - **rx == tx in all 5 transfers** covering CPOL/CPHA = 00, 10, 01, 11 and a second prescaler (div 4 and 9), with 1–40 ns injected miso jitter and non-palindromic bytes (A3 5C 96 3A C7); slave-side srx == tx proves the mosi stream; sclk idle level == CPOL after every transfer; exactly **16 sclk edges** (8 clocks) per transfer; transfer length 81/161 clk ≈ 16·(div+1)+2; exactly one done pulse per transfer (5); re-runs bitwise identical. **3/3** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py` (needs `iverilog`/`vvp` on PATH)

Educational synthesizable RTL verified with Icarus Verilog only — not synthesis/timing verified, no silicon/compliance claim. Deterministic (fixed jitter sequence).

| Item | Value |
|---|---|
| FSM | IDLE → RUN (16 half-cycles, hc 0..15) → FIN; done pulse 1 clk |
| CPOL/CPHA | runtime inputs; CPHA=0 samples on leading edge, CPHA=1 on trailing |
| Prescaler | sclk half-period = (div+1) clk cycles; tested div = 4 and 9 |
| Transfer | 8 clocks, MSB first, ss_n low throughout, sclk returns to CPOL |
| Jitter test | slave loopback with per-transfer miso delay 1..40 ns (< min half-period 50 ns) |
| Flow | `iverilog -g2012` + `vvp` |

## Quick start

Python 3 with numpy/matplotlib (pytest for tests) plus Icarus Verilog on PATH. No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 7 checks, builds+runs the iverilog sim, figure  (<2 s)
python3 -m pytest                # 3 tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 one-line-broken RTL mutants  (<5 s)
```

Manual RTL run:

```
iverilog -g2012 -o sim_spi tb/tb_spi.v rtl/spi_master.v && vvp sim_spi | tail -3
```

## Engineering why

Master rx == tx and slave srx == tx in all 4 CPOL/CPHA modes under jitter pin the edge-polarity logic (G01/G03); idle level pins CPOL handling (G02); edge count and cycle count pin the FSM and prescaler (S01/S02); done pulse count pins transfer completion (S03); determinism (D01). Mutants break one line each: sample-edge polarity, wrong bit launched (CPHA=1) or shifted (CPHA=0), wrong idle level at finish, ss_n stuck high, finish one half-cycle early, prescaler off by one, rx never captured.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS, Icarus Verilog 11.0).

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pytest 9.0.2, Icarus Verilog 11.0 (iverilog/vvp)
...
  G01 master rx == tx, all 5 transfers (jittered)  a3->a3 5c->5c 96->96 3a->3a c7->c7   PASS
  G03 slave srx == tx (mosi MSB-first)             a3 5c 96 3a c7                          PASS
  G02 sclk idle level == CPOL after each transfer  0 1 0 1 0                               PASS
  S01 exactly 16 sclk edges per transfer           16 16 16 16 16                          PASS
  S02 transfer ~ 16*(div+1)+2 clk cycles           81/82 ... 161/162                       PASS
  S03 exactly one done pulse per transfer          NDONES 5                                PASS
  D01 re-run bitwise identical                     equal                                   PASS

7/7 checks passed
exit code 0
```

Figure: `docs/img/spi_timing.png` (transfer length vs 16·(div+1)+2 per mode).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_spi.py ...                                                      [100%]

============================== 3 passed in 0.84s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) — each mutant breaks one line of a temp copy of `rtl/spi_master.v`, rebuilt and re-run:

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   sample-edge polarity inverted              caught   failing: G01, G03
  M2   CPHA=1 launches wrong bit                  caught   failing: G03
  M3   CPHA=0 shifts wrong bit                    caught   failing: G03
  M4   idle level at finish wrong (~cpol)         caught   failing: G02
  M5   ss_n never asserted                        caught   failing: G01, G03, S01
  M6   finish one half-cycle early (hc==14)       caught   failing: G01, G03, S01, S02
  M7   prescaler reload off by one                caught   failing: G01, G03, S02
  M8   rx never captured in FIN                   caught   failing: G01

8/8 mutants caught
exit code 0
```

## Layout

```
rtl/spi_master.v           CPOL/CPHA/prescaler inputs, IDLE/RUN/FIN FSM, shift loops
tb/tb_spi.v                5 jittered loopback transfers (behavioral slave), RES lines
main.py                    7-check driver: iverilog build + vvp run + parsing
tests/                     3 pytest tests around the sim flow
tools/negative_gate.py     8 one-line RTL mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
