# 69 - 48 V vs 380 V DC data-center distribution efficiency calculator

## In plain words

**When does a higher distribution voltage save energy in a data center?**

1. The comparison holds the useful computing load fixed and works backward through each chain of power converters.
2. It calculates the current needed at each bus voltage, then uses conductor resistance and the square of current to estimate wiring loss.
3. A higher voltage reduces current for the same power. Compare that saving with the losses of any extra conversion stages to find the overall effect.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#69)**

[![DC distribution efficiency · 48 V and 380 V · Copper area (mm²)](../docs/motion/69.gif)](https://shonzinger-spec.github.io/ee-portfolio/#69)

## Simulation output

![Arch compare](docs/img/arch_compare.png)

![Waste matrix](docs/img/waste_matrix.png)

## Design and test details

- **What it is:** a parametric **energy-balance simulation** comparing three power-distribution architectures for a data hall: a traditional multi-stage AC-DC chain (UPS → PDU → server PSU → VRM), a **48 V low-voltage DC** plant, and a **380 V high-voltage DC (HVDC)** plant. It models copper transmission-line losses `P = 2 I² ρ L / A` over varying cable cross-sections (out+return pair, ρ = 1.72e-8 Ω·m), per-stage conversion efficiencies from grid AC down to the 12 V server rail, and annualizes everything over 8760 h into **total annual energy-waste matrices** over load × distance × copper area.
- **Why it matters:** at 1 MW the 48 V bus carries ~20.8 kA, so the same copper loses `(48/380)² ≈ 1.6%` of what 380 V loses — line loss is a pure `I²R` penalty of low voltage, while 380 V pays a slightly better conversion chain. The calculator makes the trade-off quantitative: which architecture wastes the least annual energy for a given hall size, cable run and copper budget.
- **What was done:** `hvdc/model.py` (disclosed formulas: bus current, conductor resistance, line loss, conversion-chain product efficiency, annual waste, waste matrix). Verified the usual way: a 15-check validation script, 7 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **15/15** checks pass. Reference hall (1 MW IT, 50 m, 95 mm²): 48 V line loss **7858 kW** vs 380 V **125 kW** (ratio 0.01596 = (48/380)² exactly); chain efficiencies 380 V 89.74% > 48 V 83.70% > AC 76.14%; annual waste **380 V: 2099 MWh/yr vs 48 V: 70 544 MWh/yr (3.0%) vs AC: 71 583 MWh/yr**; energy conservation exact; annual = hourly × 8760 exact; the (5 loads × 3 lengths × 7 areas) matrix is positive, monotone in load and anti-monotone in copper, and 380 V wins in **every cell** (max 49.5% of 48 V). **7/7** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation with disclosed textbook-style stage efficiencies. No data center was measured and no efficiency claim is made for any real product.

| Item | Value |
|---|---|
| Architectures (simulated) | AC multi-stage (94/90/90%), 48 V DC (93/90%), 380 V HVDC (96.5/93%) |
| Reference hall | 1 MW IT, 50 m run, 95 mm² Cu; bus currents 20 833 A (48 V) vs 2 632 A (380 V) |
| Line loss @1 MW/50 m/95 mm² | 48 V: 7.858 MW; 380 V: 125.4 kW; ratio = (48/380)² = 0.01596 |
| Chain efficiency | AC 76.14% < 48 V 83.70% < 380 V 89.74% |
| Annual waste @ reference | AC 71 583 > 48 V 70 544 > 380 V 2 099 MWh/yr |
| Matrix | 5 loads (0.1–10 MW) × 3 lengths (10–100 m) × 7 areas (10–400 mm²); 380 V < 48 V in all 105 cells |
| Determinism | analytic model, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 15 checks, metrics, figures in docs/img/  (<1 s)
python3 -m pytest                # 7 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (<1 s)
```

The library on its own:

```python
from hvdc import total_annual_waste
for arch in ("ac_multistage", "48vdc", "380vdc"):
    w = total_annual_waste(1e6, arch, 50.0, 95.0)
    print(f"{arch:<14s} {w['total_kwh']/1e3:10.1f} MWh/yr "
          f"(line {w['line_kwh']/1e3:.1f}, conv {w['conv_kwh']/1e3:.1f})")
```

## Engineering why

Each physical ingredient is pinned against an absolute constant, not itself: P01 fixes copper resistivity at 1.72e-8 and the two-conductor geometry (mutants M1/M6), P02/P03 pin the 1/A and (V_lo/V_hi)² scalings (M2/M3), C01/C02 pin the conversion chain product and its loss formula (M4), E01/E02 pin conservation and the 8760 h annualization (M5/M8), and G01/S03–S06 pin the waste matrix's shape, positivity, monotonicity and the 380 V advantage in every cell (M7).

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no data center was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  P01 R = 2 rho L / A, copper rho = 1.72e-8 ohm m     R = 1.810526e-02 ohm        PASS
  P02 loss ~ 1/A: quarter area -> 4x loss             ratio = 4.0000              PASS
  P03 380 V loss = (48/380)^2 of 48 V                 7858.19 kW vs 125.38 kW (0.01596) PASS
  P04 bus currents P/48 and P/380                     20833 A vs 2631.6 A         PASS
  C01 chain ordering 380 > 48 > AC                    89.74% > 83.70% > 76.14%    PASS
  C02 conv loss = P(1/eta - 1)                        194.74 kW at 1 MW           PASS
  E01 conservation P_in = P_it + P_line + P_conv      9.052930 MW exact           PASS
  E02 annual = hourly x 8760 h                        70 543 669.1 kWh/yr exact   PASS
  S01 380 V < 80% of 48 V annual waste                2099.3 vs 70543.7 MWh (3.0%) PASS
  S02 380 V beats AC chain                            2099.3 vs 71582.8 MWh/yr    PASS
  G01 matrix (5,3,7) finite/positive                  2.03e5 .. 1.308e11 kWh/yr   PASS
  S03 waste decreases monotonically with copper area  max increase -2.18e4       PASS
  S04 waste increases monotonically with load         monotone over 5 loads       PASS
  S05 380 V matrix < 48 V matrix in every cell        max ratio 49.5%             PASS
  S06 400 mm^2 Cu: 380 V line loss < 5% of load       29778.4 W = 2.98% of 1 MW   PASS

15/15 checks passed
exit code 0
```

Figures: `docs/img/waste_matrix.png` (log-log heatmaps of annual waste vs load and copper area, L = 50 m, both architectures) and `docs/img/arch_compare.png` (bar chart at the reference hall).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_hvdc.py .......                                                  [100%]

============================== 7 passed in 0.06s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   single conductor (no return path)    caught      failing: P01
  M2   loss grows with area                 caught      failing: P02, S03, S06
  M3   48 V current used for 380 V bus      caught      failing: P03, P04, S01, S06
  M4   conversion efficiencies equalized    caught      failing: C01
  M5   wrong annual hours (1000)            caught      failing: E02
  M6   aluminum resistivity                 caught      failing: P01
  M7   negative line loss                   caught      failing: S01, S02, G01, S03, S04, S05
  M8   conservation broken (2x line)        caught      failing: E01

8/8 mutants caught
exit code 0
```

## Layout

```
hvdc/                      model.py (bus current, R, line loss, chain eta, annual waste, matrix)
main.py                    15-check validation script + figures
tests/                     7 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
