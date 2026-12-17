# 63 - Data-center short-circuit matrix (Zbus) analysis + breaker AIC check

## In plain words

**Would the same fault draw the same current at every point in a network?**

1. The program converts line and source impedances into a network model that describes the electrical paths back to each source.
2. It applies a simulated fault at each bus and uses the appropriate paths for a balanced fault or a fault to ground.
3. The resulting current depends on the impedance seen from that location. Comparing peak and sustained values with equipment ratings identifies cases for further review.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#63)**

[![Short-circuit levels · Three phase and Line to ground · Voltage factor](../docs/motion/63.gif)](https://shonzinger-spec.github.io/ee-portfolio/#63)

## Simulation output

![Fault levels](docs/img/fault_levels.png)

## Design and test details

- **What it is:** an automated **matrix-based short-circuit fault analysis** for a 480 V data-center radial network: utility source (500 MVA, X/R 15) → 2 MVA transformer (uk 6%, Dyn) → main LV switchboard bus → 100 m cable → PDU bus. It builds the **positive/negative/zero-sequence bus impedance matrices** by Ybus inversion, computes **symmetrical 3-phase and line-to-ground fault currents** plus the **asymmetrical peak** `ip = κ√2·I"k`, and verifies the installed **circuit-breaker AIC (breaking capacity) ratings** against the fault levels at each bus.
- **Why it matters:** a breaker must interrupt the maximum fault current at its bus; if I"k exceeds its AIC rating the breaker can fail catastrophically. The sequence networks, the √3 / c-voltage factors, and the R/X-dependent κ are each load-bearing — drop one and the fault level or the safety verdict changes.
- **What was done:** `scfault/network.py` (disclosed element data, sequence Zbus by inversion), `scfault/fault.py` (3ph, SLG, κ/ip, breaker evaluation). Every Zbus number is cross-checked against an independent series-impedance hand calc. Verified the usual way: a 12-check validation script, 5 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **12/12** checks pass - Zbus symmetric, driving-point impedance grows downstream (7.37 → 18.66 mΩ); 3ph faults **41.35 kA at the main bus** and **16.34 kA at the PDU**, matching the hand calc to < 0.5%; SLG 40.92 / 10.88 kA (< 3ph, as expected with the Z0 path); κ = 1.751 (main) → ip = 102.4 kA; installed breakers 65 kA / 18 kA pass with 1.6x / 1.1x margin; an undersized 10 kA PDU breaker is correctly flagged; the AIC comparison provably uses I"k, not ip. **5/5** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

Disclosed textbook method in the style of IEC 60909 / IEEE 1584 (c = 1.1, sequence networks, κ = 1.02 + 0.98·e^(−3R/X)) on simulated network data. No IEEE/IEC compliance claim; no real installation was analyzed.

| Item | Value |
|---|---|
| Network (simulated) | 480 V; source 500 MVA X/R 15; 2 MVA xfmr uk 6% X/R 10 Dyn; 100 m cable R1 9.91 mΩ / X1 8 mΩ, Z0 = 3R1 + j3.5X1 |
| Method | Ybus inversion per sequence → Zbus; I"k = c·Un/(√3·|Z1kk|); SLG = √3·c·Un/|Z1+Z2+Z0|; ip = κ√2·I"k |
| 3ph faults | main 41.35 kA, PDU 16.34 kA (hand calc matches < 0.5%) |
| SLG faults | main 40.92 kA, PDU 10.88 kA |
| Asym peak | κ 1.751 / 1.143 → ip 102.4 kA main, 26.4 kA PDU |
| Breakers | 65 kA main (1.6x margin), 18 kA PDU (1.1x); 10 kA PDU correctly flagged |
| Determinism | matrix algebra, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 12 checks, metrics, figure in docs/img/  (<1 s)
python3 -m pytest                # 5 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (<1 s)
```

The library on its own:

```python
from scfault import build_sequence_zbus, three_phase, slg, peak_asym, rx_ratio
nets = build_sequence_zbus()
names, z1 = nets[1]
for k, n in enumerate(names):
    ik = three_phase(z1, k)
    print(f"{n}: I\"k = {ik/1e3:.2f} kA, SLG = {slg(z1, nets[2][1], nets[0][1], k)/1e3:.2f} kA, "
          f"ip = {peak_asym(ik, rx_ratio(z1, k))[0]/1e3:.1f} kA")
```

## Engineering why

Zbus structure is pinned (G01 symmetry/positivity, G02 downstream growth), fault currents against an independent series hand calc (S01–S03, A01–A02), the asymmetrical peak via the κ formula and bus R/X (P01/P02), and the safety verdict by margin checks, an undersized-breaker flag, and a proof that the AIC comparison uses I"k rather than ip (B01–B03). Mutants attack the zero sequence, √3, the c factor, cable R, the AIC quantity, κ, Zbus symmetry, and the SLG zero-sequence term.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation on disclosed data; no real installation was analyzed.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 Zbus symmetric, positive driving-point R/X        Z1 diag [0.718+7.337j 10.628+15.337j] mOhm  PASS
  G02 |Z| grows downstream                               7.373 < 18.660 mOhm                       PASS
  S01 3ph @ main vs hand calc (< 0.5%)                   41.348 vs 41.348 kA                       PASS
  S02 3ph @ PDU vs hand calc (< 0.5%)                    16.336 vs 16.336 kA                       PASS
  S03 3ph decreases downstream                           41.35 -> 16.34 kA                         PASS
  A01 SLG @ main vs sequence hand calc (< 0.5%)          40.923 vs 40.923 kA                       PASS
  A02 SLG < 3ph at both buses                            40.92<41.35; 10.88<16.34 kA               PASS
  P01 kappa in (1,2), main > 1.4; ip = k*sqrt2*I"k       kappa 1.751/1.143, ip 102.36/26.40 kA     PASS
  P02 bus R/X vs hand calc (< 1%)                        0.098 vs 0.098                            PASS
  B01 installed AIC 65/18 kA: no violations              margins 1.6x / 1.1x                       PASS
  B02 undersized 10 kA PDU breaker flagged               ['pdu_bus: I"k 16.3 kA exceeds AIC 10 kA'] PASS
  B03 AIC comparison uses I"k not ip                    41.3 < 50 kA < ip 102.4 -> no violation   PASS

12/12 checks passed
exit code 0
```

Figure: `docs/img/fault_levels.png` (3ph / SLG / asymmetrical-peak fault levels per bus vs the AIC ratings).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_scfault.py .....                                                  [100%]

============================== 5 passed in 0.06s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   zero sequence = positive sequence        caught      failing: A01, A02
  M2   missing sqrt(3) in 3ph fault             caught      failing: S01, S02, B01, B03
  M3   c voltage factor dropped to 1.0          caught      failing: S01, S02, A02
  M4   cable resistance ignored (X only)        caught      failing: B01, B03
  M5   AIC compared against asym peak ip        caught      failing: B01, B03
  M6   kappa forced to 1                        caught      failing: P01
  M7   Zbus made asymmetric                     caught      failing: G01
  M8   SLG without zero-sequence term           caught      failing: A01, A02

8/8 mutants caught
exit code 0
```

## Layout

```
scfault/                   network.py (elements, sequence Zbus), fault.py (3ph/SLG/ip/breakers)
main.py                    12-check validation script + figure
tests/                     5 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
