# 59 - Battery State-of-Health degradation tracker (multi-year EV fleet)

## In plain words

**How do heat and repeated use affect battery life differently?**

1. The model follows a daily pattern of use and calculates capacity lost while the cell ages and while charge moves through it.
2. It updates remaining capacity day by day and repeats the calculation at two temperatures.
3. Compare when each curve crosses the same capacity threshold. The difference is a projection under the assumed use pattern and aging rates.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#59)**

Cell fills compare remaining capacity across the recorded range for the two temperatures.

[![Battery capacity fade · 25 °C and 35 °C · Time (years)](../docs/motion/59.gif)](https://shonzinger-spec.github.io/ee-portfolio/#59)

## Simulation output

![Soh degradation](docs/img/soh_degradation.png)

## Design and test details

- **What it is:** a multi-year **battery degradation / SoH predictive simulation** for an EV-fleet-style duty profile. A disclosed semi-empirical model combines **calendar aging** (`A·exp(−Ea/RT)·V^γ` per day — temperature Arrhenius + voltage power law) with **cyclic aging** (`A_cyc·C^α·DoD^β` per Ah of throughput, tracking Ah-throughput, mean C-rate and depth of discharge), grows internal resistance proportionally to fade (`ΔR/R0 = K_R·(1−SoH)`), and reports SoH = Q/Q0 and years-to-EOL at 80% over a 10-year daily simulation.
- **Why it matters:** capacity fade and resistance growth decide when a pack hits end of life — and they compound: hot storage ages the pack even parked, hard driving ages it per Ah. The Arrhenius sign, the Kelvin conversion, the DoD/C-rate exponents, cumulative Ah tracking, and the Q-based (not R-based) SoH are each load-bearing.
- **What was done:** `soh/model.py` (disclosed constants, daily simulation, analytic calendar/cyclic forms, Arrhenius ratio, years-to-EOL). Every component is checked against its own analytic form. Verified the usual way: an 11-check validation script, 6 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **11/11** checks pass - Ah-throughput 54 750 Ah over 10 yr; calendar-only fade 0.101017 matches analytic exactly; fade(45°C)/fade(25°C) = 2.43 matches Arrhenius; cyclic-only fade 0.149705 matches `A_cyc·C^α·DoD^β·Ah/Q0` exactly; total fade 0.250723 = superposition; SoH monotone 1.0 → 0.7493; **EOL at 7.98 yr (25°C) vs 6.46 yr (35°C)**; R/R0 monotone to 1.376 with the K_R coupling exact. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Simulated textbook-style semi-empirical model on a disclosed driving profile (40 km/day, 0.15 kWh/km, 400 V pack, C 0.4, DoD 0.6, 25°C, 3.7 V). No real EV fleet data, no battery warranty or lifetime claim.

| Item | Value |
|---|---|
| Model | calendar `A e^(−Ea/RT) V^γ` + cyclic `A_cyc C^1.2 DoD^1.5` per Ah; ΔR/R0 = 1.5·(1−SoH) |
| Profile (simulated) | 60 Ah cell, 400 V pack, 15 Ah/day, 10 yr x 365 days = 54 750 Ah |
| Fade @ 10 yr | calendar 10.1% + cyclic 15.0% = 25.1% → SoH 0.749 |
| EOL (SoH ≤ 80%) | 7.98 yr @ 25°C; 6.46 yr @ 35°C; Arrhenius 45/25°C ratio 2.43 |
| Resistance | R/R0 = 1.376 at year 10, monotone, exactly 1.5x the fade |
| Determinism | daily sums, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 11 checks, metrics, figure in docs/img/  (<1 s)
python3 -m pytest                # 6 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (<1 s)
```

The library on its own:

```python
from soh import Params, simulate, years_to_eol
p = Params(t_c=35.0)
s = simulate(p)
print(f"SoH after {p.years} yr at 35 C: {s['soh'][-1]*100:.1f}%, "
      f"R/R0 {s['r_rel'][-1]:.3f}, EOL {years_to_eol(p):.1f} yr")
```

## Engineering why

Each aging channel is isolated and pinned against its analytic form (C01 calendar-only, C02 Arrhenius ratio, Y01 cyclic-only, Y02 superposition), the trajectory invariants are checked (G01/P01/S01 monotonicity and Ah accumulation), EOL behavior against fixed windows and temperature ordering (S02/S03), and the resistance coupling exactly (R01/R02). Mutants attack the Arrhenius sign, Kelvin conversion, DoD and C-rate exponents, accumulation, SoH source, EOL threshold, and voltage exponent.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-15 on macOS). Everything is simulation on a disclosed profile.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-15, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 per-day arrays of length 3650                       len 3650                        PASS
  P01 Ah-throughput accumulates                           54750.0 Ah                      PASS
  C01 calendar-only fade vs analytic                      0.101017 vs 0.101017            PASS
  C02 Arrhenius ratio 45/25 C                             sim 2.43 vs theory 2.43         PASS
  Y01 cyclic-only fade vs analytic                        0.149705 vs 0.149705            PASS
  Y02 superposition calendar + cyclic                     0.250723 vs 0.250723            PASS
  S01 SoH monotone                                        0.9999 -> 0.7493                PASS
  S02 EOL within 6-10 yr                                  7.98 yr                         PASS
  S03 35 C fleet EOL earlier                              6.46 < 7.98 yr                  PASS
  R01 R/R0 monotone, in (1.2, 2.0)                        1.3761                          PASS
  R02 R - 1 = K_R (1 - SoH)                               0.376084 vs 0.376084            PASS

11/11 checks passed
exit code 0
```

Figure: `docs/img/soh_degradation.png` (SoH% and R/R0 vs years for 25°C and 35°C fleets, EOL line).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_soh.py ......                                                  [100%]

============================== 6 passed in 0.09s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   Arrhenius sign flipped                   caught      failing: C01, C02, Y02, S02, S03, R01
  M2   Celsius used instead of Kelvin           caught      failing: C02, S02, S03
  M3   DoD exponent dropped                     caught      failing: S02
  M4   fade not accumulated (no cumsum)         caught      failing: C01, Y01, Y02, S02, S03, R01
  M5   SoH taken from R growth                  caught      failing: C01, Y01, Y02, S02, R02
  M6   EOL threshold moved to 70%               caught      failing: S02
  M7   C-rate exponent sign flipped             caught      failing: S02, R01
  M8   voltage exponent dropped to 1            caught      failing: S02, S03

8/8 mutants caught
exit code 0
```

## Layout

```
soh/                       model.py (disclosed constants, simulate, analytic forms, EOL)
main.py                    11-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
