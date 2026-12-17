# 85 - Silicon photonics MZI modulator (carrier-plasma dispersion model)

## In plain words

**How can an electrical signal change the brightness of light in a chip?**

1. A splitter sends light down two paths. Applying a voltage changes the speed and loss of light in the active path.
2. When the paths meet again, the difference in the waves’ phases determines how strongly they reinforce or cancel each other.
3. Follow the power curve as voltage changes. The brightest and darkest points show the usable contrast of the modeled modulator.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#85)**

Two optical paths recombine at the gold output. Its radius tracks transmitted power.

[![Mach–Zehnder modulator · Optical power · Drive(V)](../docs/motion/85.gif)](https://shonzinger-spec.github.io/ee-portfolio/#85)

## Simulation output

![Mzi transfer and rf](docs/img/mzi_transfer_and_rf.png)

## Design and test details

- **What it is:** a physics-based behavioral model of a silicon Mach-Zehnder interferometer (MZI) electro-optic modulator: the Soref-Bennett carrier-plasma dispersion equations turn injected carrier density into a refractive-index change and an absorption change, which become a phase shift and an insertion-loss penalty in one MZI arm; a first-order carrier-lifetime low-pass gives the dynamic response to an RF drive; the output field, modulation depth and chirp factor are evaluated from the MZI transfer.
- **Why it matters:** in silicon photonics the free-carrier plasma effect is what makes a phase shifter work at all - and it couples phase and loss, which is exactly what produces chirp (the frequency sweep of the modulated light) and sets the insertion-loss penalty. The dynamic limit is set by carrier lifetime: past ~1/(2 pi tau) the phase can no longer follow the drive, and the modulation depth rolls off. Getting the dN^0.8 power law, the phase/loss coupling, or the low-pass wrong changes every headline number.
- **What was done:** `photonics/plasma.py` (delta_n, delta_alpha, Henry factor), `photonics/mzi.py` (phase shift, loss, field/power transfer, carrier low-pass, RF response, chirp from the instantaneous output frequency). Verified the usual way: a 12-check validation script, 10 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **12/12** checks pass - dn(1e18) = **-3.02e-3**, phase shift **-1.728 rad/V** over a 1 mm arm, insertion loss **0.369 dB/V**, quadrature bias gives exactly P_in/2, DC modulation depth over +/-1 V is **0.9998** with extinction P_min = **9.2e-5**, the 1 GHz / 10 MHz modulation-depth ratio **0.019** matches the carrier-lifetime low-pass analytically, MD falls monotonically from 0.32 to 3.9e-4 over 1 MHz..10 GHz, pure-phase chirp at quadrature is **-0.993** (theory -1), and absorption shifts it to **-1.001**. **10/10** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation with textbook Soref-Bennett coefficients at 1550 nm. No silicon chip, PDK data or hardware exists here, and nothing is a claim about a real device or performance.

| Item | Value |
|---|---|
| Device (simulated) | MZI, one 1 mm phase-shifter arm, quadrature bias pi/2, C = 1e17 cm^-3/V, tau = 10 ns, 1550 nm |
| Plasma model | dn = -(8.8e-22 dN + 8.5e-18 dN^0.8); dalpha = 8.5e-18 dN + 6.2e-18 dN^0.8 cm^-1 |
| Static | -1.728 rad/V, 0.369 dB/V loss penalty; dn(1e18) = -3.02e-3 |
| DC transfer | P(0 V) = 0.500 (quadrature); MD(+/-1 V) = 0.9998; P_min = 9.2e-5 |
| Dynamic | first-order carrier low-pass; MD(1 GHz)/MD(10 MHz) = 0.019 = analytic; MD 0.32 -> 3.9e-4 over 1 MHz..10 GHz |
| Chirp | pure-phase quadrature alpha_H = -0.993 (theory -1); with absorption -1.001; Henry factor 9.8e-4 -> 1.4e-3 over 1e17..1e18 |
| Determinism | closed-form + FFT, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 12 checks, metrics, figure in docs/img/  (~2 s)
python3 -m pytest                # 10 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the model  (~5 s)
```

The library on its own:

```python
from photonics import MZI
m = MZI()
print(f"{m.phase_shift(1.0):.3f} rad/V, {m.loss_db(1.0):.3f} dB/V")
print(f"P at quadrature: {m.power(0.0):.3f}")
print(f"MD at 1 GHz: {m.rf_response(1e9, 0.5, 0.5)[0]:.2e}")
```

## Engineering why

The plasma effect couples index and loss through the same carrier density, so dn and dalpha are not independent - C01-C03 pin each formula, M01-M03 pin the transfer consequences, and CH01/CH02 pin the chirp: with pure phase modulation a single-arm MZI at quadrature has alpha_H = -1 analytically, and adding the plasma absorption measurably shifts it. The dynamic checks D01/D02 rest on the first-order carrier equation tau dN/dt + N = C V(t), whose frequency response 1/(1+j 2 pi f tau) sets the modulation-depth rolloff - mutant M5 removes the low-pass and D01/D02 catch it.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  C01 dn(1e18 cm^-3) matches the plasma formula            dn = -3.0151e-03 (expected -3.0151e-03)        PASS
  C02 phase shift per volt = k0*dn*L (negative)            -1.7284 rad/V (expected -1.7284)               PASS
  C03 insertion-loss penalty = 4.343*dalpha*L_cm (positive) 0.369 dB/V (expected 0.369)                    PASS
  M01 quadrature bias gives P_out = P_in/2                 P(0 V) = 0.500000 (P_in = 1)                   PASS
  M02 modulation depth over +/-1 V swing >= 0.95           MD = 0.9998                                    PASS
  X01 extinction at the null is deep                       P_min = 9.17e-05                               PASS
  M03 insertion loss at 0.5 V ...                          IL 0.185 dB, P(0.5 V) = 0.9018 < lossless 0.9114 PASS
  D01 MD(1 GHz)/MD(10 MHz) matches low-pass ratio          measured 0.019, analytic 0.019                 PASS
  D02 MD strictly decreases with RF frequency              3.22e-01 -> ... -> 3.85e-04 PASS
  CH01 pure-phase single-arm MZI at quadrature: chirp = -1 alpha_H = -0.9929                              PASS
  CH02 absorption shifts the chirp                         alpha_H = -1.0009 vs -0.9929                   PASS
  H01 Henry factor grows with carrier density              9.838e-04 -> 1.391e-03                         PASS

12/12 checks passed
exit code 0
```

Figure: `docs/img/mzi_transfer_and_rf.png` (DC transfer curve; modulation depth vs RF frequency on log-log).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_photonics.py ..........                                                  [100%]

============================== 10 passed in 0.06s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   dN^0.8 term dropped from dn              caught      failing: C01, M02, X01, H01
  M2   phase-shift sign flipped                 caught      failing: C02
  M3   loss computed from dn, not dalpha        caught      failing: C03
  M4   quadrature bias ignored                  caught      failing: M01, M02, X01
  M5   carrier lifetime low-pass removed        caught      failing: D01, D02
  M6   chirp frequency factor wrong             caught      failing: CH01
  M7   RF depth measured on voltage             caught      failing: D01, D02
  M8   shifter length dropped from phase        caught      failing: C02, CH01

8/8 mutants caught
exit code 0
```

## Layout

```
photonics/                 plasma.py (Soref-Bennett), mzi.py (transfer, RF, chirp)
main.py                    12-check validation script + figure
tests/                     10 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
