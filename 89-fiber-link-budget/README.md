# 89 - Fiber optic dispersion link budget tool (simulated long-haul link)

## In plain words

**Why can a fiber link become unreliable even when each amplifier restores the signal level?**

1. A span of fiber weakens and spreads the optical signal. An amplifier restores power but contributes noise of its own.
2. The program carries signal power, accumulated noise and pulse spreading forward from one span to the next.
3. Compare the signal-to-noise ratio and estimated error rate as spans are added. Restoring brightness cannot undo noise already introduced upstream.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#89)**

Both markers show the signal quality at the selected span count. The cable represents the link.

[![Optical link budget · OSNR · Spans](../docs/motion/89.gif)](https://shonzinger-spec.github.io/ee-portfolio/#89)

## Simulation output

![Ber and penalty](docs/img/ber_and_penalty.png)

![Osnr vs spans](docs/img/osnr_vs_spans.png)

## Design and test details

- **What it is:** a Python link-budget and transmission simulation for a long-haul single-mode fiber link: cascaded 80 km spans punctuated by EDFAs, tracking fiber attenuation, splices and connectors, chromatic dispersion, polarization-mode dispersion, ASE noise from every amplifier, the cascaded OSNR, and the resulting BER curve. Every formula is the textbook one and is named next to the code.
- **Why it matters:** in a real amplified link the power budget is not the binding constraint - the amplifiers restore the power after every span. What limits reach is noise accumulation (OSNR falls 10 dB per 10 spans because noise powers add) and chromatic dispersion (pulse broadening grows linearly with distance, so uncompensated 10 Gb/s over 800 km at 1550 nm is not viable). Getting those two laws wrong - e.g. averaging OSNR instead of summing noise powers, or making PMD grow linearly with distance - is exactly the kind of bug that survives a demo and kills a design review.
- **What was done:** `fiber_link/` models a `Span` (attenuation + splice/connector loss, CD, PMD), an `EDFA` (gain, noise figure, two-polarization ASE power in the 0.1 nm reference bandwidth), a `Link` (N spans with gain = loss, cascaded OSNR via the harmonic sum, Gaussian dispersion power penalty, PMD in quadrature, budget margin) and the BER model (Q = sqrt(OSNR_lin), BER = 0.5*erfc(Q/sqrt(2)) - the standard rule of thumb where BER 1e-12 needs ~17 dB OSNR). Verified the way a validation engineer would: an 11-check scripted validation, 10 unit tests, and 8 deliberately broken versions of the models that the checks must catch.
- **Headline result:** all **11/11** checks pass - an 80 km span loses exactly **17.14 dB**, the 10 x 80 km design (2.5 Gb/s) closes with **20.8 dB** margin, cascaded OSNR matches the analytic `P_tx/(N*P_ase)` to 0.01 dB (**23.39 dB** over 10 spans, falling strictly from 33.4 dB at 1 span), accumulated CD is **13600 ps/nm**, the 10 Gb/s dispersion-limited reach is **588 km** so 800 km pays **2.27 dB** penalty, PMD is **2.83 ps** (0.7% of a bit period), and BER at the design point is **3.9e-47** while -20 dBm TX gives **7.5e-2**. **10/10** tests and **8/8** negative-gate mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation with generic ITU-T G.652-like constants. No fiber was measured, no hardware exists, and nothing here is a claim about a real cable, amplifier, product or standard compliance.

| Item | Value |
|---|---|
| Fiber (simulated) | alpha 0.20 dB/km, splice 0.08 dB x 8/span, connector 0.5 dB, D 17 ps/nm/km, PMD 0.1 ps/sqrt(km), 1550 nm |
| Span loss | 80 km span = 17.14 dB; 10 spans = 171.4 dB raw |
| EDFA | gain = span loss, NF 4.5 dB; ASE = 2*n_sp*h*nu*B0*(G-1), B0 = 0.1 nm = 12.5 GHz |
| OSNR | per-span 33.39 dB at 0 dBm TX; cascade = P_tx/(N*P_ase): 23.39 dB over 10 spans, -10 dB per 10 spans |
| Dispersion | CD 13600 ps/nm over 800 km; 10 Gb/s reach 588 km; penalty 2.27 dB at 800 km (5*log10(1+(d_tau/T)^2)) |
| PMD | 2.83 ps over 800 km (quadrature law D_pmd*sqrt(L)), 0.7% of a 2.5 Gb/s bit period |
| BER | Q = sqrt(OSNR_lin), BER = 0.5*erfc(Q/sqrt(2)); design BER 3.9e-47, -20 dBm TX BER 7.5e-2 |
| Determinism | closed-form models, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or fiber plant is needed.

```
pip install -r requirements.txt
python3 main.py                  # 11 checks, metrics, figures in docs/img/  (~1 s)
python3 -m pytest                # 10 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the models  (~2 s)
```

The library on its own:

```python
from fiber_link import Link, Span, ber_from_osnr_db

link = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0), bitrate_gbps=2.5)
r = link.result()
print(f"OSNR {r.osnr_db:.2f} dB, CD {r.cd_ps_nm:.0f} ps/nm, PMD {r.pmd_ps:.2f} ps, "
      f"margin {r.margin_db:.1f} dB")
print(f"BER {ber_from_osnr_db(r.osnr_eff_db):.2e}")
```

## Engineering why

Two laws carry the project and both are pinned by checks and mutants. First, noise powers add, so the cascaded OSNR is the harmonic sum `1/OSNR = sum(1/OSNR_i)` - with gain = loss this collapses to `P_tx/(N*P_ase)`, i.e. exactly -10 dB per 10 spans; O01 verifies the measured cascade against that closed form computed from first principles (not through the EDFA class, so a broken noise figure cannot satisfy it), and mutant M3 swaps the sum for a min and fails. Second, dispersion accumulates linearly in distance (CD = D*L, pulse broadening d_tau = CD*linewidth) while PMD accumulates in quadrature (PMD = D_pmd*sqrt(L)) - different laws, both verified (C01/C02 and P01), with M5 and M6 breaking each one. The BER model is the disclosed Gaussian approximation Q = sqrt(OSNR_lin); M4 flips the erfc sign and B01/B02 catch it.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  F01 80 km span loss = alpha*L + splices + connector      17.14 dB (expected 17.14)                      PASS
  F02 design link (10 x 80 km) closes with margin          raw loss 171.4 dB, rx 0.0 dBm, penalty 0.24 dB, margin 20.8 dB PASS
  O01 10-span OSNR matches analytic cascade (P_tx / (N * P_ase)) measured 23.39 dB, analytic 23.39 dB (per-span 33.39 dB) PASS
  O02 OSNR strictly decreases with span count              33.4 dB (1 span) -> 23.4 dB (10 spans)         PASS
  C01 accumulated CD = D * total km                        13600 ps/nm over 800 km                        PASS
  C02 10 Gb/s dispersion-limited reach = T_bit/(D*d_lambda); 800 km exceeds it and pays > 2 dB reach 588.2 km (expected 588.2), penalty at 800 km 2.27 dB PASS
  P01 PMD = D_pmd*sqrt(L) and stays under 0.1 bit period at 2.5 Gb/s PMD 2.828 ps (expected 2.828), 0.7% of bit period PASS
  B01 BER at design point (2.5 Gb/s, 10 spans) below 1e-12 OSNR_eff 23.15 dB -> BER 3.88e-47              PASS
  B02 BER strictly decreases over TX sweep 0..10 dBm       3.9e-47 -> ... -> 0.0e+00 PASS
  B03 BER at -20 dBm TX is worse than 1e-3                 BER 7.53e-02                                   PASS

11/11 checks passed
exit code 0
```

Figures: `docs/img/osnr_vs_spans.png` (cascaded OSNR vs span count) and `docs/img/ber_and_penalty.png` (BER vs TX power; dispersion penalty vs distance at 10 Gb/s).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_models.py ..........                                                  [100%]

============================== 10 passed in 0.02s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log) - each mutant breaks exactly one model safeguard and must make at least one check FAIL:

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   splice/connector loss dropped            caught      failing: F01, B02
  M2   EDFA noise figure ignored                caught      failing: O01, B02
  M3   OSNR cascade = min, not noise sum        caught      failing: O01, O02, B02, B03
  M4   BER erfc sign flipped                    caught      failing: B01, B02
  M5   chromatic dispersion not accumulated     caught      failing: F03, C01, C02
  M6   PMD linear instead of sqrt               caught      failing: P01
  M7   budget margin sign flipped               caught      failing: F02, F03
  M8   dispersion penalty ignored               caught      failing: F03, C02

8/8 mutants caught
exit code 0
```

## Layout

```
fiber_link/                span / EDFA / link-cascade / BER models
main.py                    11-check validation script + figures
tests/                     10 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
