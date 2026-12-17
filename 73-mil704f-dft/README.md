# 73 - Avionics MIL-STD-704F-style 400 Hz-class DFT power profiler (115 V AC, 360-800 Hz VF)

## In plain words

**How do you measure distortion when an aircraft’s supply frequency changes?**

1. The generator combines an AC waveform with harmonics, offset and noise at a known operating frequency.
2. The analyzer finds the main frequency from the spectrum and measures components at multiples of that estimate.
3. Compare the recovered frequency and distortion with the injected values. A fixed frequency assumption would put the measurement points in the wrong places.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#73)**

[![Aircraft power spectrum · Bus voltage · Time (ms)](../docs/motion/73.gif)](https://shonzinger-spec.github.io/ee-portfolio/#73)

## Simulation output

![Dft spectrum](docs/img/dft_spectrum.png)

## Design and test details

- **What it is:** an airborne power-quality **monitor simulation** in the style of MIL-STD-704F: it synthesizes an aircraft's primary **115 V AC variable-frequency (360-800 Hz)** bus - corrupted with generator switching noise, DC offset, and non-linear avionics-load harmonics - measures it with a **high-resolution DFT** (Hann window + 16x zero-padding + parabolic peak interpolation for the fundamental, windowed Goertzel bins for harmonics 1-20), and runs **automated limit checks** that flag out-of-spec voltage, frequency, THD, single-harmonic spikes, and DC content.
- **Why it matters:** avionics loads are only allowed to see a clean bus. The monitor has to nail the fundamental frequency even with switching noise present (sub-0.02 Hz here), recover individual harmonic amplitudes without fundamental leakage, and flag both gross THD violations *and* a single out-of-limit harmonic even when total THD is fine. Missing the windowing, the interpolation, or the per-harmonic limit each let a bad bus pass.
- **What was done:** `power704/waveform.py` (deterministic waveform + noise + harmonic synthesis, true RMS), `power704/dft.py` (zero-padded spectrum, frequency estimator, harmonic bins, THD, windowed DC), `power704/limits.py` (disclosed simulated limit table + evaluator). Verified the usual way: a 10-check validation script, 6 pytest tests, and 8 mutants of the measurement chain that the checks must catch.
- **Headline result:** all **10/10** checks pass - clean 417 Hz/115 Vrms capture: f = 417.0000 Hz (err 1.3e-5 Hz), Vrms = 115.05; same under switching noise + 2%/1.5% harmonics (err < 0.02 Hz); injected 3rd/5th harmonics recovered to < 0.3% relative; THD = 2.500% exactly matches analytic sqrt(2%^2+1.5%^2); clean THD 0.0001%; in-spec noisy capture passes with zero violations; the bad capture (120 V, 850 Hz, 6% 5th harmonic, 0.5 V DC) is flagged on all five categories; a 4% 3rd-harmonic spike with THD 4% < 5% is still caught by the per-harmonic limit; the 360-800 Hz sweep (12 points) is estimated with max error 2e-5 Hz; 850 Hz is flagged out-of-band. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Everything is simulation against a disclosed, textbook-style limit table. No aircraft power system was measured and no MIL-STD-704F compliance is claimed.

| Item | Value |
|---|---|
| Bus (simulated) | 115 Vrms nominal, VF 360-800 Hz; fs = 200 kHz, N = 32768/capture |
| DFT | Hann + 16x zero-pad, parabolic peak interp; windowed Goertzel bins k=1..20 |
| Simulated limits | 108-118 Vrms, 360-800 Hz, THD <= 5%, single harmonic <= 3.5%, |DC| <= 0.1 V |
| Accuracy | freq err 1.3e-5 Hz clean / < 0.02 Hz noisy; sweep max err 2e-5 Hz; harmonics < 0.3% rel; THD exact to 0.000% |
| Flags | bad capture: voltage + frequency + THD + DC + harmonic 5; 4% 3rd spike caught per-harmonic; 850 Hz out-of-band |
| Determinism | formulaic noise/harmonics, no randomness |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 10 checks, metrics, figure in docs/img/  (~2 s)
python3 -m pytest                # 6 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken measurement chains  (~5 s)
```

The library on its own:

```python
from power704 import noisy_wave, estimate_frequency, harmonic_amplitudes, thd, evaluate
x = noisy_wave(417.0, 200e3, 32768, harmonics={5: 6.0})
f0 = estimate_frequency(x, 200e3)
h = harmonic_amplitudes(x, 200e3, f0)
print(f"f0 = {f0:.3f} Hz, THD = {thd(x, 200e3, f0)*100:.2f}%")
print(evaluate(115.0, f0, thd(x, 200e3, f0), 0.0, list(h)).violations)
```

## Engineering why

The measurement chain is pinned at each stage: parabolic interpolation gives sub-bin frequency accuracy (D01/D02, mutant M1 removes it), the Hann window in the harmonic bins kills fundamental leakage so injected harmonics are recovered cleanly (H01, mutant M7), THD uses the fundamental as denominator (H02, mutant M2), DC is measured via the windowed bin-0 rather than a plain mean which leaks the fundamental (L01, mutant M8), and the limit table is checked per category - including the per-harmonic limit that catches a single 4% spike under an acceptable THD (L03, mutant M4) - plus voltage (M3) and frequency band (M5) limits, and true RMS (M6).

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no aircraft bus was measured.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  D01 clean 417 Hz / 115 Vrms: freq within 0.02 Hz, Vrms within 0.1%  f = 417.0000 Hz, Vrms = 115.0508 PASS
  D02 same estimate with switching noise + harmonics                 f = 417.0000 Hz (err 0.0000) PASS
  H01 injected 3rd/5th harmonics recovered within 3%                 3rd 2.3000 (inj 2.3000), 5th 1.7254 (inj 1.7250) PASS
  H02 THD matches analytic sqrt(2%^2+1.5%^2)                          THD = 2.500% (expect 2.500%) PASS
  H03 clean waveform THD < 0.5%                                      THD = 0.0001% PASS
  L01 in-spec noisy capture passes with zero violations               violations = none PASS
  L02 out-of-spec capture flagged on voltage/freq/THD/DC             5 violations PASS
  L03 single-harmonic spike (3rd 4%, THD 4% < 5%) still flagged       violations ['harmonic 3 at 4.00% ...'] PASS
  L04 360-800 Hz sweep, every frequency within 1 Hz                   max err 0.0000 Hz over 12 points PASS
  L05 850 Hz capture flagged out-of-band                             ['frequency 850.00 Hz outside 360-800'] PASS

10/10 checks passed
exit code 0
```

Figure: `docs/img/dft_spectrum.png` (waveform snippet + DFT spectrum with harmonic markers at 1/3/5 x f0).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_power704.py ......                                                  [100%]

============================== 6 passed in 0.12s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   no parabolic peak interpolation      caught      failing: D01, D02
  M2   THD on wrong denominator             caught      failing: H02, H03, L01, L03
  M3   voltage limits widened               caught      failing: L02
  M4   per-harmonic limit dropped           caught      failing: L03
  M5   frequency band widened               caught      failing: L02, L05
  M6   plain-mean 'RMS'                     caught      failing: D01, L01
  M7   unwindowed harmonic bins             caught      failing: H01
  M8   DC as plain mean (leaky)             caught      failing: L01

8/8 mutants caught
exit code 0
```

## Layout

```
power704/                  waveform.py (synth), dft.py (spectrum/freq/harmonics/THD/DC), limits.py (table + evaluate)
main.py                    10-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
