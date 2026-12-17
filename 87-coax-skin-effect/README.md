# 87 - Coaxial cable high-frequency skin-effect model (distributed-parameter line sim)

## In plain words

**Why does a sharp voltage pulse become rounded after traveling through a cable?**

1. The program breaks a pulse into frequency components. At higher frequencies, current crowds toward the surface of the conductor, raising its effective resistance.
2. The cable model changes the amplitude and phase of each component according to distance and then reconstructs the pulse.
3. Compare the leading edge before and after 10 m. Losing the high-frequency components that form a sharp edge makes the transition more gradual.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#87)**

Rotate the coaxial cable cutaway. Markers compare the input and the pulse after ten metres.

[![Coaxial cable skin effect · Input and After 10 m · Time (ns)](../docs/motion/87.gif)](https://shonzinger-spec.github.io/ee-portfolio/#87)

## Simulation output

![Pulse and attenuation](docs/img/pulse_and_attenuation.png)

## Design and test details

- **What it is:** a distributed-parameter (telegrapher's-equation) simulator for an extended coaxial cable, built from scratch in Python: skin depth `delta = sqrt(2 rho / (omega mu))`, surface resistance `R_s = rho/delta`, frequency-dependent per-unit-length conductor resistance `R'(f) = R_s / (2 pi a)`, dielectric conductance `G'(f) = 2 pi omega eps tan_delta / ln(b/a)`, the propagation constant `gamma = sqrt((R'+jwL')(G'+jwC'))` and characteristic impedance `Z0`, and transient pulses propagated through the cable in the frequency domain with `H(f) = exp(-gamma(f) l)`.
- **Why it matters:** at high frequency the current in a coax no longer uses the whole copper cross-section - it crowds into a surface layer of depth delta, so the resistance grows as sqrt(f) (not linearly, and not at all at DC). That frequency-dependent loss plus dielectric dissipation is what rounds off fast pulse edges over long cable runs; a simulator that gets the exponent wrong predicts the wrong cable length for a given rise time.
- **What was done:** `coax/skin.py` (skin depth, surface resistance, R'(f) with a smooth DC/skin blend), `coax/line.py` (RG-58-like geometry a=0.5 mm, b=1.75 mm, PE eps_r=2.25, tan_delta=2e-4; L', C', G'(f), gamma(f), Z0(f), H(f,l)), `coax/pulse.py` (Gaussian pulses, FFT propagation, 10-90% rise-time measurement). Verified the usual way: an 11-check validation script, 11 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **11/11** checks pass - skin depth falls as 1/sqrt(f) (**65.2 um at 1 MHz vs 2.06 um at 1 GHz**, ratio 31.62 = sqrt(1000)), R' grows as sqrt(f) (**0.259 ohm/m at 10 MHz -> 2.59 ohm/m at 1 GHz**, ratio 10.00) and recovers the DC value 0.0214 ohm/m at 1 kHz, Z0 is **50.08 ohm** in the quasi-TEM regime, attenuation at 1 GHz is **0.252 dB/m** (full gamma matches the first-order R/2Z0 + GZ0/2 to 5%), |H(1 GHz, 10 m)| = **2.52 dB**, a 1 ns pulse through 50 m comes out with a **1.60 ns** edge (vs 1.00 ns in), degradation grows monotonically with length (1.03 -> 1.07 -> 1.60 ns over 1/10/50 m), and a 10 ns pulse degrades only **+2.3%** vs **+7.5%** for the 1 ns pulse over 10 m - the frequency dependence of skin effect, measured. **11/11** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation with textbook formulas and generic RG-58-like geometry. No cable was measured, no hardware exists, and nothing here is a claim about a real product or standard compliance.

| Item | Value |
|---|---|
| Cable (simulated) | a=0.50 mm, b=1.75 mm, eps_r=2.25, tan_delta=2e-4, copper rho=1.68e-8 ohm m |
| Skin depth | delta = sqrt(2 rho/(omega mu)): 65.23 um @ 1 MHz, 2.063 um @ 1 GHz |
| Conductor R' | R_dc 0.0214 ohm/m; R'(10 MHz)=0.259, R'(1 GHz)=2.592 ohm/m (sqrt(f) law) |
| Line parameters | Z0 = 50.08 ohm @ 1 MHz; alpha(1 GHz) = 0.252 dB/m; G' linear in f (1.256e-4 S/m @ 1 GHz) |
| Transfer | H(f,l) = exp(-gamma(f) l); 2.52 dB at 1 GHz over 10 m |
| Pulses | 40 GS/s FFT sims; 1 ns edge -> 1.60 ns after 50 m; length sweep 1.03/1.07/1.60 ns; 10 ns edge +2.3% vs 1 ns +7.5% over 10 m |
| Determinism | closed-form models + FFT, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 11 checks, metrics, figure in docs/img/  (~2 s)
python3 -m pytest                # 11 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the model  (~5 s)
```

The library on its own:

```python
from coax import Cable, gaussian_pulse, propagate, rise_time_10_90, alpha_db_per_m

c = Cable()
print(f"alpha(1 GHz) = {alpha_db_per_m(c, 1e9):.3f} dB/m")
y, t = gaussian_pulse(16384, 40e9, 100e-9, 1e-9 / 1.6867)   # 1 ns edge
y_out = propagate(y, 40e9, c, 50.0)
print(f"rise {rise_time_10_90(y, 40e9)*1e9:.2f} ns -> "
      f"{rise_time_10_90(y_out, 40e9)*1e9:.2f} ns after 50 m")
```

## Engineering why

The skin-effect law is the heart of the project: delta = sqrt(2 rho/(omega mu)) makes R'(f) proportional to sqrt(f) once delta << a, and the checks pin both the 1/sqrt(f) depth law (K01) and the sqrt(f) resistance ratio (K02) plus the DC recovery (K03), with mutants M1-M3 breaking each. The pulse checks then show the consequence: H(f) = exp(-gamma l) has a sqrt(f)-dependent magnitude (loss) and a sqrt(f)-dependent phase (dispersion), which is why the 1 ns edge slows to 1.60 ns over 50 m while the 10 ns edge barely notices (P02-P04); M5-M8 break the units, the length, the sign and the FFT normalisation of H so those checks have teeth.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  K01 skin depth falls as 1/sqrt(f): ...                 65.23 um vs 2.063 um, ratio 31.62              PASS
  K02 R'(f) grows as sqrt(f) in the skin regime          R'(10 MHz)=0.2592 ohm/m, R'(1 GHz)=2.592 ohm/m, ratio 10.00 (sqrt(100)=10) PASS
  K03 R'(1 kHz) recovers the DC value                    R'(1 kHz)=0.02139 vs R_dc=0.02139 ohm/m        PASS
  T01 Z0 ~ 50 ohm in the quasi-TEM regime (1 MHz)        |Z0(1 MHz)| = 50.08 ohm                        PASS
  T02 alpha(1 GHz) matches first-order R/2Z0 + GZ0/2     full 0.02903 Np/m vs approx 0.02903 Np/m (0.252 dB/m) PASS
  D01 dielectric conductance G'(f) is linear in f        G'(1 GHz)=1.256e-04 S/m, G'(100 MHz)=1.256e-05 S/m PASS
  P01 |H(1 GHz, 10 m)| = exp(-alpha*l)                   2.521 dB over 10 m (expected 2.521)            PASS
  P02 1 ns pulse through 50 m rises much slower ...      rise 1.000 ns -> 1.600 ns over 50 m            PASS
  P03 rise-time degradation grows with cable length      1.03 ns -> 1.07 ns -> 1.60 ns                  PASS
  P04 relative degradation 10 ns vs 1 ns over 10 m       1 ns pulse: +7.5%; 10 ns pulse: +2.3%          PASS
  P05 pulse peak after 10 m attenuated but not destroyed peak ratio 0.891 (|H(1 GHz)| = 0.748)          PASS

11/11 checks passed
exit code 0
```

Figure: `docs/img/pulse_and_attenuation.png` (input vs output pulse through 10 m; attenuation vs frequency on a log-log scale).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_coax.py ...........                                                  [100%]

============================== 11 passed in 0.13s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   skin depth without sqrt                caught      failing: K01, K02, K03, T01, T02, P01, P02, P03
  M2   R'(f) linear in f, not sqrt(f)         caught      failing: K02
  M3   skin effect ignored (DC only)          caught      failing: K02, P02, P03, P04
  M4   loss tangent dropped from G'           caught      failing: D01
  M5   dB/m used as Np/m in H                 caught      failing: P01
  M6   cable length not applied in H          caught      failing: P01, P02, P03, P04
  M7   attenuation sign flipped (gain)        caught      failing: P01, P02, P03, P04, P05
  M8   FFT normalisation broken               caught      failing: P05

8/8 mutants caught
exit code 0
```

## Layout

```
coax/                      skin.py (skin effect), line.py (telegrapher), pulse.py (FFT propagation)
main.py                    11-check validation script + figure
tests/                     11 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
