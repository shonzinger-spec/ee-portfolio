# 83 - Microstrip directional coupler S-parameter solver (even/odd-mode, 1-10 GHz)

## In plain words

**How can a circuit sample a radio signal without sending most of it away from the main path?**

1. Two nearby copper traces share electric and magnetic fields. Their widths, spacing and length determine how strongly they interact.
2. The program estimates how waves travel along the pair and calculates the signal reaching each port across a frequency sweep.
3. Compare the main output with the sampled and isolated ports. The desired sample should be strong enough to measure while little energy leaks in the unwanted direction.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#83)**

The strips brighten with relative coupled and through levels across the sweep.

[![Directional coupler · Coupled and Through · Frequency(GHz)](../docs/motion/83.gif)](https://shonzinger-spec.github.io/ee-portfolio/#83)

## Simulation output

![Coupler sparams](docs/img/coupler_sparams.png)

## Design and test details

- **What it is:** an analytical microwave network model of a high-frequency microstrip parallel-line directional coupler: the even- and odd-mode characteristic impedances (`Z0e = Z0*sqrt((1+C)/(1-C))`, `Z0o = Z0*sqrt((1-C)/(1+C))`), each mode propagated as a single line of electrical length `theta(f)` on a dispersive microstrip, combined into the full 4-port S-parameters S11/S21/S31/S41 across a 1-10 GHz sweep - with directivity and insertion-loss tracking.
- **Why it matters:** a backward-wave coupler's whole specification is where the coupled power goes: at the design frequency (theta = pi/2) the model must give S11 = S31 = 0, |S41| = C and |S21| = sqrt(1-C^2), and power must be conserved at every frequency. Off-center the coupling rolls off and the insertion loss varies - the frequency-dependent deviations a real sweep would show. Getting the even/odd split or the port combination wrong silently swaps the coupled and isolated ports.
- **What was done:** `coupler/microstrip.py` (Hammerstad quasi-static Z0 and eps_eff plus a simplified Kirschning-Jansen dispersion), `coupler/coupler.py` (even/odd mode 2-port S per mode via the line ABCD matrix, combined into 4-port S; directivity and insertion loss). Verified the usual way: an 8-check validation script, 9 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **8/8** checks pass - at 5 GHz, |S11| = 8.3e-17, S41 = +0.3162 exactly the 10 dB coupling, |S21| = 0.9487 = sqrt(1-C^2); power conserved to 4.4e-16 over 37 sweep points; |S41| peaks at center (0.258 at 3 GHz, 0.255 at 7 GHz); directivity > 300 dB at 6 GHz (isolated port numerically zero at center); insertion loss 0.457 dB at center = -10log10(1-C^2), dropping to 0.14-0.16 dB off-center; theta(f) rises monotonically 0.308 -> 3.257 rad and hits pi/2 at 5 GHz. **9/9** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation with textbook formulas on an FR4-like substrate (eps_r = 4.4, h = 0.635 mm). No board was fabricated or measured, and nothing here is a claim about a real product or standard compliance.

| Item | Value |
|---|---|
| Coupler (simulated) | Z0 = 50 ohm, 10 dB coupling C = 0.3162, Z0e = 69.37 ohm, Z0o = 36.04 ohm, quarter-wave l = 8.246 mm at 5 GHz |
| Line | w = 0.6 mm, h = 0.635 mm, eps_r = 4.4; Z0(0.6 mm) = 73.0 ohm, Z0(1.2 mm) = 50.6 ohm; eps_eff 3.159 (1 MHz) -> 4.359 (100 GHz) |
| S-params at 5 GHz | S11 = 8.3e-17, S31 ~ 0, S41 = +0.3162, S21 = 0.9487 |
| Sweep 1-10 GHz | power conserved to 4.4e-16; coupling peaks at center; D(6 GHz) = 307.7 dB |
| Insertion loss | 0.457 dB at 5 GHz (= -10log10(1-C^2), band max); 0.159 dB at 2 GHz, 0.139 dB at 8 GHz |
| Determinism | closed-form even/odd model, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 8 checks, metrics, figure in docs/img/  (~1 s)
python3 -m pytest                # 9 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the model  (~3 s)
```

The library on its own:

```python
from coupler import Coupler, s_params
c = Coupler(z0=50.0, coupling=0.3162)          # 10 dB coupler @ 5 GHz
s = s_params(c, 5e9)
print({k: round(abs(v), 4) for k, v in s.items()})
print(f"directivity at 6 GHz: {c.directivity_db(6e9):.1f} dB")
```

## Engineering why

The even/odd decomposition is the load-bearing step: each mode is a plain line of impedance Z0m, its 2-port S follows from the line ABCD matrix with the system Z0 as reference, and the 4-port combines as S11 = (S11e+S11o)/2, S21 = (S21e+S21o)/2, S31 = (S21e-S21o)/2, S41 = (S11e-S11o)/2 - which at theta = pi/2 yields exactly S11 = S31 = 0, S41 = C, S21 = sqrt(1-C^2) (C01), and power conservation holds at every frequency because the combination is unitary (C02). Mutants M1/M2/M4 attack exactly this structure (swapped modes, swapped ports, ignored split), M7 attacks the Z0e/Z0o-vs-C relation, and M3/M8 attack the dispersive theta(f) that sets where the peak lands.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 Z0 falls with trace width; ~50 ohm class on FR4      Z0(w=0.6mm) = 73.0 ohm, Z0(w=1.2mm) = 50.6 ohm PASS
  G02 effective permittivity disperses with frequency ...  ee(1 MHz) = 3.159, ee(100 GHz) = 4.359, eps_r = 4.4 PASS
  C01 at 5 GHz: S11 = S31 = 0, S41 = +C (real), |S21| = sqrt(1-C^2) |S11|=8.33e-17, |S41|=0.3162, |S21|=0.9487     PASS
  C02 power conserved at every frequency ...               max deviation 4.44e-16 over 37 points          PASS
  C03 coupling |S41| peaks at the design frequency          |S41| 3 GHz 0.258 < 5 GHz 0.316, 7 GHz 0.255   PASS
  D01 directivity > 30 dB within +/-20% of center          D(4 GHz) = inf dB, D(6 GHz) = 307.7 dB         PASS
  I01 IL at center = -10log10(1-C^2) and is the band maximum ... IL(5 GHz) = 0.457 dB (expected 0.457), IL(2 GHz) = 0.159 dB, IL(8 GHz) = 0.139 dB PASS
  F01 electrical length theta(f) rises monotonically ...    theta(1 GHz) = 0.308 rad -> theta(10 GHz) = 3.257 rad; theta(5 GHz) = 1.5708 PASS

8/8 checks passed
exit code 0
```

Figure: `docs/img/coupler_sparams.png` (|S41|/|S21|/|S11|/|S31| in dB vs frequency, 1-10 GHz).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_coupler.py .........                                                  [100%]

============================== 9 passed in 0.01s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   Z0e/Z0o swapped                      caught      failing: C01
  M2   S31/S41 ports swapped                caught      failing: C01, C03, D01
  M3   dispersion dropped from theta        caught      failing: C01, C03, I01, F01
  M4   mode split ignored in S21            caught      failing: C01, C02, I01
  M5   directivity inverted                 caught      failing: D01
  M6   IL from coupled port                 caught      failing: I01
  M7   coupling formula wrong               caught      failing: C01, D01, I01
  M8   frequency dispersion disabled        caught      failing: G02

8/8 mutants caught
exit code 0
```

## Layout

```
coupler/                   microstrip.py (Z0, eps_eff, dispersion), coupler.py (even/odd S-params)
main.py                    8-check validation script + figure
tests/                     9 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
