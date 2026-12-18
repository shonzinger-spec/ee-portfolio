# Sliding-window image buffer

## In plain words

**How can a pixel stream supply nine neighbors at once?**

1. Feed an eight-column image through a hardware line buffer with each pixel labeled by its index.
2. Compare every valid three-by-three window against a software raster scan.
3. Follow the corner indices across a row boundary and watch which pixels remain in the window.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#47)** · [Run data](../docs/data/47.json)

[![Sliding-window image buffer](../docs/motion/47.gif)](https://shonzinger.com/lab/#47)

Gold tiles show the active 3 × 3 pixel window in raster order.

## Design notes

- **What it is:** a **synthesizable Verilog** memory architecture (`rtl/line_buffer.v`) that feeds a streaming pixel array into a parallel CNN accelerator: **three cascaded dual-port shift registers** (one per row delay, each `IMG_W` pixels deep) cache the serial horizontal rows, and the **three newest entries of each register form a continuous 3×3 kernel window exposed every clock cycle**. It uses shift-register (LUTRAM-style) taps only — **no block RAM read cycles** for the window. An inline Icarus testbench (`tb/tb_line_buffer.v`) streams an 8×6 test image and prints every valid window; `main.py` checks the stream against an independent Python model.
- **Why it matters:** the window must be exactly the 3×3 neighborhood ending at the current pixel, valid only from row 2 / col 2 onward, and each streamed pixel must be reused 9 times from the registers (read once from the stream) — that's the whole point of line buffers vs re-reading BRAM. The cascade wiring, the window taps, and the valid flag (row AND column) are each load-bearing.
- **What was done:** `rtl/line_buffer.v` + `tb/tb_line_buffer.v` + `main.py` (iverilog/vvp flow, Python golden model, 6 checks). Verified the usual way: 6 validation checks, 3 pytest tests, and 8 RTL mutants (one broken line each in a temp copy, rebuilt and re-run) that the checks must catch.
- **Headline result:** all **6/6** checks pass - **24 valid windows** = (8−2)·(6−2), 48 pixels streamed (each read once); **all 24 window words match the Python golden model**; first window = (0,1,2, 8,9,10, 16,17,18) exactly; every fully-interior pixel appears in **exactly 9 windows**; re-runs bitwise identical. **3/3** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py` (needs `iverilog`/`vvp` on PATH)

Educational synthesizable RTL verified with Icarus Verilog only — not synthesis/timing verified, no FPGA vendor or CNN-accelerator product claim. Deterministic test image.

| Item | Value |
|---|---|
| Architecture | 3 cascaded IMG_W-deep pixel shift registers (lb0/lb1/lb2), window = 3 newest entries of each, row-major |
| Test image | 8×6, 8-bit pixels, pixel value = stream index |
| Windows | 24 valid = (W−2)(H−2); valid from pixel index 2W+2 with col ≥ 2 |
| Reuse | each pixel read from stream once (NFED 48); interior pixels appear in exactly 9 windows |
| Golden check | all 24 window words match the independent Python line-buffer model |
| Flow | `iverilog -g2012` + `vvp`, parameters `-Ptb_line_buffer.IMG_W/IMG_H` |

## Quick start

Python 3 with numpy/matplotlib (pytest for tests) plus Icarus Verilog on PATH. No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 6 checks, builds+runs the iverilog sim, figure  (<1 s)
python3 -m pytest                # 3 tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 one-line-broken RTL mutants  (<1 s)
```

Manual RTL run:

```
iverilog -g2012 -o sim_lb tb/tb_line_buffer.v rtl/line_buffer.v && vvp sim_lb | head
```

## Engineering why

Window count and single-read streaming are pinned (G01/S01); every window word against the Python golden model (S02); the first window's exact contents pin row/column orientation (S03); the 9× reuse property pins the no-reread claim (S04); determinism (D01). Mutants break one line each: window tap off by one, broken cascades (lb1 from din, lb2 stuck), wrong valid row threshold, dropped column check, ignored input, swapped window rows, stuck column counter.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS, Icarus Verilog 11.0).

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pytest 9.0.2, Icarus Verilog 11.0 (iverilog/vvp)
...
  G01 valid window count = (W-2)(H-2) = 24      NVALID 24, sim 24, py 24        PASS
  S01 streamed pixels = W*H (read once)          NFED 48                        PASS
  S02 every window word = Python golden          24/24 match                    PASS
  S03 first window = (0,1,2,8,9,10,16,17,18)     exact                          PASS
  S04 interior pixels in exactly 9 windows       min/max 9/9                    PASS
  D01 re-run identical                           bitwise equal                  PASS

6/6 checks passed
exit code 0
```

Figure: `docs/img/line_buffer_window.png` (test image and first 3×3 window).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_line_buffer.py ...                                                 [100%]

============================== 3 passed in 0.16s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) — each mutant breaks one line of a temp copy of `rtl/line_buffer.v`, rebuilt and re-run:

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   window tap off by one                    caught      failing: S02, S03
  M2   lb1 cascade broken (fed from din)        caught      failing: S02, S03
  M3   lb2 not cascaded (stuck at 0)            caught      failing: S02, S03
  M4   valid row threshold wrong                caught      failing: G01, S02, S03
  M5   column-valid check dropped               caught      failing: G01, S02
  M6   input pixel ignored                      caught      failing: S02, S03
  M7   window rows swapped (lb2 <-> lb0)        caught      failing: S02, S03
  M8   column counter stuck at 0                caught      failing: G01, S02, S03

8/8 mutants caught
exit code 0
```

## Layout

```
rtl/line_buffer.v          3 cascaded row shift registers + 3x3 window taps + valid flag
tb/tb_line_buffer.v        streams 8x6 test image, prints every valid window
main.py                    6-check driver: iverilog build + vvp run + Python golden model
tests/                     3 pytest tests around the sim flow
tools/negative_gate.py     8 one-line RTL mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
