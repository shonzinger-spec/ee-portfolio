# Direct digital waveform synthesis

## In plain words

**How can a fixed clock produce different output tones?**

1. Load a tuning word into a digital phase accumulator.
2. Use the high phase bits to address the waveform table and compare RTL samples with a software reference.
3. Inspect sample steps and use the spectrum in the report to distinguish the main tone from spurs.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#45)** · [Run data](../docs/data/45.json)

[![Direct digital waveform synthesis](../docs/motion/45.gif)](https://shonzinger.com/lab/#45)

## Design notes

- **What it is:** a **synthesizable Verilog** Direct Digital Synthesis block (`rtl/dds.v`): a **32-bit phase accumulator** that increments by a user-provided **frequency tuning word (FTW)** every clock edge; **phase truncation** maps the top 12 accumulator bits into a **sine look-up ROM** (4096 × 12-bit, structural ROM initialized once — infers block ROM on FPGA); output is a signed 12-bit sample. An inline Icarus testbench (`tb/tb_dds.v`) streams 4096 samples; `main.py` runs the FFT and checks spectral purity against an independent Python DDS model.
- **Why it matters:** the output frequency is exactly `FTW · f_clk / 2^32`, so the peak FFT bin, the SFDR (spurious-free dynamic range) set by truncation + LUT quantization, and the full-scale amplitude are each pinned by one check. A wrong truncation shift, a stuck accumulator, or a degraded LUT silently wrecks the spectrum.
- **What was done:** `rtl/dds.v` + `tb/tb_dds.v` + `main.py` (iverilog/vvp flow, 4096-pt FFT in numpy, Python golden model, 8 checks). Verified the usual way: 8 validation checks, 3 pytest tests, and 8 RTL mutants (one broken line each in a temp copy, rebuilt and re-run) that the checks must catch.
- **Headline result:** all **8/8** checks pass - FTW = bin 100 → **FFT peak exactly at bin 100** of 4096, doubling FTW → bin 200; **SFDR 88.7 dB** (≥ 80 required); peak amplitude 2047 (full scale), mean 0.000; first 64 samples match the Python golden model with **0 LSB** deviation; FTW=0 gives constant 0; re-runs bitwise identical. **3/3** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py` (needs `iverilog`/`vvp` on PATH)

Educational synthesizable RTL verified with Icarus Verilog only — not synthesis/timing verified, no EDA-vendor tool or hardware claim. Deterministic.

| Item | Value |
|---|---|
| Phase accumulator | 32-bit, `acc += FTW` per clock, wraps mod 2^32 |
| Phase truncation | top 12 bits → ROM index (PB parameter) |
| Sine ROM | 2^12 × 12-bit signed, full scale ±2047 |
| Frequency | f_out = FTW · f_clk / 2^32; test FTWs = bins 100, 200 of 4096 |
| Spectral purity | SFDR 88.7 dB over 4096-pt FFT |
| Flow | `iverilog -g2012` + `vvp`, parameter override `-Ptb_dds.FTW` |

## Quick start

Python 3 with numpy/matplotlib (pytest for tests) plus Icarus Verilog on PATH. No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 8 checks, 3 iverilog sims, figure  (<2 s)
python3 -m pytest                # 3 tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 one-line-broken RTL mutants  (<5 s)
```

Manual RTL run:

```
iverilog -g2012 -o sim_dds -Ptb_dds.FTW=32'd104857600 tb/tb_dds.v rtl/dds.v && vvp sim_dds | head
```

## Engineering why

Peak-bin accuracy pins FTW→frequency mapping (G01/G02); SFDR pins truncation + LUT quality (S01); amplitude and mean pin the ROM scaling and DC behaviour (S02/S03); the golden model pins the whole chain sample-exactly (S04, within 1 LSB for `$sin` rounding); FTW=0 pins the DC case (S05); determinism (D01). Mutants break one line each: truncation shift, stuck accumulator, ignored FTW, triangle ROM, LSB phase bits, all-ones reset, halved LUT amplitude, output offset.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS, Icarus Verilog 11.0).

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pytest 9.0.2, Icarus Verilog 11.0 (iverilog/vvp)
...
  G01 FTW=bin 100 -> FFT peak at bin 100 of 4096   peak bin 100   PASS
  G02 doubling FTW -> peak bin 200                 peak bin 200   PASS
  S01 SFDR >= 80 dB (4096-pt FFT)                  SFDR 88.7 dB   PASS
  S02 peak amplitude = 2047 (full scale)          peak 2047      PASS
  S03 mean output ~ 0                              mean 0.000     PASS
  S04 first 64 samples = Python model (1 LSB)      max dev 0 LSB  PASS
  S05 FTW=0 -> constant DC output 0                all zero       PASS
  D01 re-run bitwise identical                     equal          PASS

8/8 checks passed
exit code 0
```

Figure: `docs/img/dds_spectrum.png` (waveform + 4096-pt FFT magnitude).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_dds.py ...                                                      [100%]

============================== 3 passed in 0.28s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) — each mutant breaks one line of a temp copy of `rtl/dds.v`, rebuilt and re-run:

```
$ python3 tools/negative_gate.py   # 2026-12-15, ...
baseline: all checks pass
  M1   phase truncation shift wrong (bit 30 down)  caught   failing: G01, G02, S04
  M2   accumulator not incremented                caught   failing: G01, G02, S02, S04
  M3   FTW ignored (fixed +1 step)                caught   failing: G01, G02, S02, S04
  M4   sine ROM replaced by triangle              caught   failing: G01, G02, S01, S04
  M5   phase index = LSBs instead of MSBs         caught   failing: G01, G02, S02, S04
  M6   reset to all-ones (phase offset)           caught   failing: S04, S05
  M7   LUT amplitude halved                       caught   failing: S02, S04
  M8   output offset by +4 LSB                    caught   failing: S01, S02, S03, S04, S05

8/8 mutants caught
exit code 0
```

## Layout

```
rtl/dds.v                  32-bit phase accumulator + FTW, truncated sine ROM, signed output
tb/tb_dds.v                streams 4096 samples, one per clock, hex printout
main.py                    8-check driver: iverilog build + vvp run + numpy FFT + Python golden
tests/                     3 pytest tests around the sim flow
tools/negative_gate.py     8 one-line RTL mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
