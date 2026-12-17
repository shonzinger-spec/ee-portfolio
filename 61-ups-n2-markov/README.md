# 61 - UPS N+2 redundant Markov reliability model (CTMC)

## In plain words

**How much downtime might spare power modules prevent?**

1. The model represents each possible number of working modules as a separate state. The load stays supplied while enough modules remain available.
2. Failure and repair rates determine how often the system moves between neighboring states.
3. Add the long-run probabilities of states with too few modules to serve the load. This estimates unavailability under the assumed rates and repair model.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#61)**

[![UPS redundancy · State probability · Failed modules](../docs/motion/61.gif)](https://shonzinger-spec.github.io/ee-portfolio/#61)

## Simulation output

![Markov reliability](docs/img/markov_reliability.png)

## Design and test details

- **What it is:** a continuous-time **Markov chain (CTMC) reliability simulation** of a Tier IV-style critical power path: **M = N+2 redundant static double-conversion online UPS modules**, N needed to carry the load. States are `k = 0..M` failed modules; from state k the failure rate is `(M−k)·λ` (each working module fails independently, λ = 1/MTBF) and the repair rate is `μ` (one crew, μ = 1/MTTR). The system is down when `k ≥ 3`. The exact steady state is solved from `πQ = 0`, and the probability mass on the down states is the **exact probability of complete data-center power failure**. A battery-vs-blackout term handles outages longer than ride-through.
- **Why it matters:** the whole point of N+2 is that no single (or double) module failure kills the load. The (M−k) failure scaling, the single-crew repair rate, the k≥3 threshold, and correct normalization of π are each load-bearing — break any one and the failure probability is wrong by orders of magnitude.
- **What was done:** `upsrel/empirical.py` (disclosed illustrative MTBF/MTTR table), `upsrel/model.py` (generator matrix, exact steady state, product-form closed form, blackout tail). Verified the usual way: a 9-check validation script, 6 pytest tests, and 8 mutants of the model that the checks must catch.
- **Headline result:** all **9/9** checks pass - Q is 7×7 with zero row sums, `πQ = 0` to 3e-21; single-module unavailability u = 2.0e-5; matrix steady state matches the birth-death product form to 1e-6; **exact P(system power failure) = 9.6e-13** for N+2, vs 8.0e-9 (N+1) and 8.0e-5 (N); 6x MTTR raises P_down by 215.9x (theory 216x); P(blackout > 15 min battery) = e^(−0.5) = 0.6065 exactly; failure during a blackout = P_down·0.6065 = 5.8e-13. **6/6** tests, **8/8** mutants caught.
- **Try it:** `python3 main.py`

MTBF/MTTR values are a disclosed illustrative table, not a real reliability database (not IEEE 493 / Telcordia data). No Tier classification or availability claim for any real facility. Deterministic linear algebra.

| Item | Value |
|---|---|
| Model | birth-death CTMC, M = N+2 = 6 modules, N = 4 needed, down at k ≥ 3 |
| Inputs (illustrative) | UPS module MTBF 200 000 h, MTTR 4 h; battery 15 min; mean blackout 30 min (exponential) |
| Exact P(power failure) | 9.6e-13 (N+2); 8.0e-9 (N+1); 8.0e-5 (N) |
| Sensitivities | MTTR ×6 → P_down ×215.9 (theory 216); u_module = 2.0e-5 |
| Blackout term | P(outage > battery) = e^(−0.5) = 0.6065; P_fail in blackout = 5.8e-13 |
| Determinism | exact πQ solve, no randomness |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 9 checks, metrics, figure in docs/img/  (<1 s)
python3 -m pytest                # 6 unit tests  (<1 s)
python3 tools/negative_gate.py   # the checks against 8 broken model versions  (<1 s)
```

The library on its own:

```python
from upsrel import Params, p_down, closed_form_p_down
p = Params(n_needed=4, extra=2)
pd, pi = p_down(p)
print(f"P(system down) = {pd:.3e}; closed form {closed_form_p_down(p):.3e}")
```

## Engineering why

Chain structure is pinned (G01 zero row sums, R01 πQ=0 + normalization, A01 single-module u), the exact failure probability against the independent product-form closed form (N01/N02), redundancy monotonicity and the (λ/μ)³ MTTR scaling (N03/M01), and the blackout term against the exponential tail (B01/B02). Mutants attack the (M−k) scaling, repair-crew count, the k≥3 threshold, normalization, unit confusion (λ per second), the complemented tail probability, a leaky Q, and partial down-state mass.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is an exact linear-algebra computation on illustrative inputs.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
...
  G01 Q is 7x7 with zero row sums                        max |row sum| 2.28e-17            PASS
  R01 pi Q = 0 and sum pi = 1                            max |pi Q| 3.39e-21, sum 1.0      PASS
  A01 single module u = lambda/(lambda+mu)              u = 2.000e-05                     PASS
  N01 matrix steady state matches product form           9.599424e-13 vs 9.599424e-13      PASS
  N02 N+2 P_down < 1e-10                                 P_down = 9.599e-13                PASS
  N03 redundancy monotonic N < N+1 < N+2                 8.00e-05 > 8.00e-09 > 9.60e-13    PASS
  M01 6x MTTR -> ~216x P_down                            ratio 215.9                       PASS
  B01 P(blackout > battery) = exp(-0.5)                  0.606531                          PASS
  B02 P_fail in blackout = P_down * tail                 5.822e-13                         PASS

9/9 checks passed
exit code 0
```

Figure: `docs/img/markov_reliability.png` (steady-state distribution over failed-module states with down states in red; redundancy vs P_down).

### Tests (pytest)

`python3 -m pytest -v` (docs/pytest.log):

```
tests/test_upsrel.py ......                                                  [100%]

============================== 6 passed in 0.05s ==============================
exit code 0
```

### Negative gate (tools/negative_gate.py)

`python3 tools/negative_gate.py` (docs/negative_gate.log):

```
$ python3 tools/negative_gate.py   # 2026-12-14, ...
baseline: all checks pass
  M1   failure rate not scaled by working count caught      failing: G01, N01, N02, N03, M01
  M2   infinite repair crews (k*mu)             caught      failing: G01, R01, N01, N03, M01
  M3   failure threshold off by one (k>=4)      caught      failing: N01, M01
  M4   steady state not normalized/solved       caught      failing: R01, N01, N02, M01
  M5   lambda in per-second units               caught      failing: A01, N02, M01
  M6   blackout tail prob complemented          caught      failing: B01, B02
  M7   leaky generator (rows != 0)              caught      failing: G01, R01, N01, M01
  M8   P_down counts only first down state      caught      failing: N01

8/8 mutants caught
exit code 0
```

## Layout

```
upsrel/                    empirical.py (illustrative MTBF/MTTR table), model.py (Q, pi, P_down, blackout)
main.py                    9-check validation script + figure
tests/                     6 pytest unit tests
tools/negative_gate.py     8 mutants the checks must catch
docs/                      logs (main_py, pytest, negative_gate) + img/
```
