# 27 - IEEE 33-bus renewable dispatch study (PyPSA, synthetic profiles)

## In plain words

**Why might a feeder have to turn down solar generation even when customers need power?**

1. The model places loads and generators on a 33-bus radial network and assigns a capacity to each branch.
2. An optimizer chooses how much power each source supplies while balancing demand and keeping flows within the assumed limits.
3. Trace a reduction in solar output back to a heavily loaded branch. A local transport limit can prevent useful generation from reaching demand elsewhere.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#27)**

[![Solar curtailment on a 33-bus feeder · Normalized load and Solar availability · Time (h)](../docs/motion/27.gif)](https://shonzinger-spec.github.io/ee-portfolio/#27)

## Simulation output

![Curtailment vs pv](docs/img/curtailment_vs_pv.png)

![Dispatch stack s2](docs/img/dispatch_stack_s2.png)

![Lmp curve](docs/img/lmp_curve.png)

![Voltage band](docs/img/voltage_band.png)

## Design and test details

- **What it is:** a PyPSA planning model of the published Baran-Wu / IEEE 33-bus radial distribution feeder over one 24-hour day, with time-varying load, solar PV, wind and battery storage, and four dispatch scenarios: baseline, high-DER without storage, high-DER with storage, and a 100%-renewable-generation target.
- **Why it matters:** adding solar and wind to a small radial feeder does not only change energy totals; it creates reverse power flow, congestion and curtailment. The useful question is not "can renewable generation exceed annual load?" but "what does the network do in the hours when the generation is available but the feeder cannot take it?"
- **What was done:** I built the 33-bus, 32-branch radial tree from the published branch and load tables, assumed line ratings from a disclosed rule, and solved the PyPSA linear optimal power flow (`n.optimize()`) for each hour. The LP enforces active-power nodal balance, generator and renewable-availability limits, assumed branch thermal limits, and cyclic BESS energy dynamics with charge/discharge efficiency and a throughput-degradation cost. It does **not** enforce voltage magnitudes, reactive power or impedance-based flows; voltage and technical losses are separate deterministic post-OPF estimates and are labelled that way. Validation uses published table totals, a radial-topology gate, a hand-summed voltage path, a hand-checked branch loss, LP energy-balance and cost-decomposition audits, deterministic replay, and a curtailment sweep.
- **Headline result:** the baseline (S0) costs 4948.38 USD and imports 61.8547 MWh with maximum estimated line loading 0.605831. The S1 6.2 MW renewable fleet reaches renewable-penetration fraction 0.541972 and curtails 24.67 % of available renewable energy. Adding the 1 MW / 3 MWh BESS cuts the curtailment fraction to 0.17574 (17.57 %) and saves 166.421 USD over S1. The S3 fleet scale 2.43237 reaches renewable-penetration fraction 1.01807 (101.81 %), with curtailment fraction 0.418245 and 12.2382 MWh substation import. Congested-hour locational prices span 80.00 USD/MWh across buses, replay deltas are exactly 0, and all 26 validation checks, 70 tests and 6 negative-gate mutants pass.
- **Try it:** `python3 main.py`

The feeder is a published benchmark, but every profile, price, rating, DER site and scenario level is a synthetic design choice for this project. No real utility, feeder, hardware, market, reliability study or compliance claim is made. "100% renewable penetration" here means renewable generation divided by load energy over the day, not islanding from the substation and not zero grid interchange.

| Item | Value |
|---|---|
| Benchmark | Baran & Wu 1989 IEEE 33-bus radial feeder: 12.66 kV, 33 buses, 32 branches, 3715 kW / 2300 kvar; five normally open tie switches not modeled |
| Horizon | 24 hourly snapshots; frozen load shape with peak 1.00 at hour 20 |
| Ratings | assumed `s_nom = max(1.0 MVA, 1.5 x base-case apparent flow)` because the benchmark publishes no ampacities; measured range 1.000-6.55403 MVA |
| Substation | 10 MW import at 80 USD/MWh; export credit 40 USD/MWh capped at 2 MW; 5000 USD/MWh lost-load tripwire |
| DER fleet S1 | PV 5.0 MW at buses 11/14/17/18/25/31; wind 1.2 MW at buses 7/22/30; solar is exactly zero at night and peaks at CF 0.976664; wind mean CF 0.289154 |
| BESS | 1 MW / 3 MWh at bus 17; charge/discharge efficiency 0.95/0.95; 10 USD/MWh throughput degradation; cyclic day |
| Profiles | deterministic seeded solar and wind site factors; seeds 8130/8131; forbidden design seeds 8090-8099 unused |
| LP | active-power transport model: nodal balance, generator limits, availability, thermal branch limits, BESS store dynamics, export cap; no voltage/reactive/impedance constraint |
| Post-OPF estimates | dist-flow voltage along the radial tree, flat-voltage I^2R loss estimate, LP balance residual, cost decomposition |
| Results | S0 cost 4948.38 USD, import 61.8547 MWh, max loading 0.605831; S1 curtailment fraction 0.2467, penetration 0.541972; S2 curtailment fraction 0.17574, throughput 6.15789 MWh, savings 166.421 USD; S3 fleet scale 2.43237, penetration 1.01807, curtailment fraction 0.418245, import 12.2382 MWh |
| Scenarios | S0 baseline; S1 high-DER; S2 high-DER + BESS; S3 target with fleet scale 2.43237 |

## Quick start

Python 3.13 with PyPSA, pandas, HiGHS, numpy and matplotlib (pytest for tests). No real grid data files or solver installation beyond the pinned Python packages are needed.

```
pip install -r requirements.txt
python3 main.py                  # 26 checks, metrics, figures in docs/img/
python3 -m pytest -v             # 70 unit/regression tests
python3 tools/negative_gate.py   # six broken safeguards that checks must catch
```

The library on its own:

```python
from feeder33 import config, profiles, scenarios

profs = profiles.build_profiles()
result = scenarios.run_scenario(config.SCENARIOS["S2"], profs)
print(result.status.termination, result.curtailment_rate)
# main.py's configuration header has every frozen constant and seed
```

## Engineering why

The model separates what the optimization actually decides from what it only estimates. The LP decides active-power dispatch: it respects generator availability, branch limits and the battery's cyclic energy ledger, and it prices both battery charge and discharge throughput. Voltage and technical losses are then computed from the resulting radial flows with explicit formulas, not claimed as LP constraints. That separation is why the README can show a low estimated S0 minimum voltage close to the published AC value without pretending a linear transport model solved an AC power flow.

Curtailment is an economic/network result, not a modelling accident. With no storage, S1 curtails 24.67 % of available renewable energy even though the day's renewable energy is far below load energy, because surplus hours collide with the 2 MW export cap and congested branch ratings. The BESS shifts some of that surplus into later hours and cuts the curtailment fraction to 0.17574. The S3 target scales the fleet enough to generate more renewable energy than load consumes, and a curtailment fraction of 0.418245 is the cost of that temporal and network mismatch.

The negative gate checks the safeguards rather than the happy path: relaxing branch ratings, flattening the voltage diagnostic, removing the BESS, zeroing its degradation cost, flattening the solar shape, or moving seeds into the forbidden design block must each be caught by a named probe.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulated; no hardware was built and no real grid was studied.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pypsa 1.4.0, pandas 3.1.2, highspy 1.16.1, linopy 0.10.1, pytest 9.0.2
IEEE 33-bus radial feeder renewable OPF study 27 - main.py (simulated, open source; no real grid, no compliance claim)
Configuration
  benchmark: M. E. Baran and F. F. Wu, 'Network reconfiguration in distribution systems for loss reduction and load balancing,' IEEE Trans. Power Delivery, vol. 4, no. 2, pp. 1401-1407, Apr. 1989 (IEEE 33-bus radial distribution feeder, 12.66 kV, 33 buses, 32 branches, 3715 kW / 2300 kvar).
  horizon: 24 h x 1 h; slack bus_01 at 12.66 kV; published V_min reference 0.9131 pu @ bus 18
  line ratings: assumed s_nom = max(1.0 MVA, 1.5 x base-case apparent flow); benchmark publishes no ampacities
  substation: import 10.0 MW @ 80.0 $/MWh; export credit 40.0 $/MWh capped at 2.0 MW; VOLL 5000.0 $/MWh
  DER fleet S1: PV 5.0 MW at ['bus_11', 'bus_14', 'bus_17', 'bus_18', 'bus_25', 'bus_31']; wind 1.2000000000000002 MW at ['bus_07', 'bus_22', 'bus_30']
  BESS: 1.0 MW / 3.0 MWh at bus_17, eta 0.95/0.95, degradation 10.0 $/MWh throughput, cyclic day
  S3 sizing: available = 1.75 x load energy, one rescale pass x1.06 if penetration < 1, k <= 3.0
  sweep multipliers: (0.5, 1.0, 1.5, 2.0)
  seeds: solar 8130, wind 8131; design seeds 8090-8099 forbidden and unused
  scenario S0: baseline: grid supply only, no DER, no BESS
  scenario S1: high-DER: S1 PV/wind fleet, no BESS
  scenario S2: high-DER + BESS: S1 fleet plus 1 MW / 3 MWh battery
  scenario S3: 100% renewable-penetration target: fleet scaled, BESS kept
  C01 published table integrity                    sum 3715 kW / 2300 kvar, 33 buses, 32 branches PASS
METRIC published_total_load_mw 3.715
METRIC published_total_reactive_mvar 2.3
  C02 radial topology and connectivity             single tree rooted at bus 1, 32 branches span 33 buses PASS
METRIC branch_count 32
  C03 assumed rating rule applied                  s_nom in [1.000, 6.554] MVA PASS
METRIC rating_min_mva 1
METRIC rating_max_mva 6.55403
  C04 profile shapes and validation                load peak 1.00 @ h20; solar night zero, day max 0.977; wind mean 0.289 PASS
METRIC solar_peak_cf 0.976664
METRIC wind_mean_cf 0.289154
METRIC load_peak_hour 20
  C05 seed hygiene                                 profile seeds outside forbidden block 8090-8099 PASS
METRIC forbidden_seed_count 0
  C06 S0 baseline solves and serves all load       cost 4948.38 USD, import 61.85 MWh, no DER PASS
METRIC s0_total_cost_usd 4948.38
METRIC s0_import_mwh 61.8547
  C07 S0 LP energy balance audit                   max |residual| 1.33e-15 MW PASS
METRIC s0_max_balance_residual_mw 1.33e-15
  C08 S0 radial trunk flow identity                branch 1 flow == total published load each hour (lossless radial) PASS
METRIC s0_trunk_identity_max_err_mw 4.44e-16
  C09 S0 thermal loading with headroom             max line_loading_frac 0.606 (1.5x rating rule) PASS
METRIC s0_max_line_loading_frac 0.605831
  C10 S0 voltage estimate vs hand and published    min 0.91896 pu @ bus_18 (hand 0.91896, published AC 0.9131 pu) PASS
METRIC s0_v_min_pu_est 0.918961
METRIC s0_v_max_pu_est 1
METRIC s0_v18_hand_err_pu 3.18e-06
  C11 S0 loss estimate positive and hand-checked   2.113 MWh/day, branch-1 peak 10.98 kW (hand 10.982 kW) PASS
METRIC s0_losses_mwh_est 2.11252
METRIC s0_loss_peak_mw_est 0.174055
METRIC s0_branch1_loss_peak_mw 0.0109824
  C12 S0 LMPs flat at the grid price               all buses, all hours 80.0 $/MWh PASS
METRIC s0_lmp_min_per_mwh 80
METRIC s0_lmp_max_per_mwh 80
  C13 S1 high-DER stress materializes              curtailment 24.67 %, penetration 54.20 % PASS
METRIC s1_total_cost_usd 2309.69
METRIC s1_curtailment_rate 0.2467
METRIC s1_pv_curtailment_rate 0.303492
METRIC s1_wind_curtailment_rate 0
METRIC s1_renewable_penetration_frac 0.541972
METRIC s1_max_line_loading_frac 1
  C14 S2 BESS reduces curtailment, ledger consistent curtailment 17.57 % (S1 24.67 %), throughput 6.16 MWh PASS
METRIC s2_total_cost_usd 2143.27
METRIC s2_curtailment_rate 0.17574
METRIC s2_bess_throughput_mwh 6.15789
METRIC s2_bess_degradation_cost_usd 61.5789
METRIC s2_bess_cost_savings_usd 166.421
METRIC s2_renewable_penetration_frac 0.593025
METRIC s2_max_line_loading_frac 1
  C15 S3 100% renewable-penetration target reached fleet scale k=2.432 (single-pass), penetration 101.81 %, curtailment 41.82 % PASS
METRIC s3_der_scale 2.43237
METRIC s3_renewable_penetration_frac 1.01807
METRIC s3_curtailment_rate 0.418245
METRIC s3_total_cost_usd 518.713
METRIC s3_import_mwh 12.2382
METRIC s3_max_line_loading_frac 1
  C16 LMP sanity: bounded, decoupled under congestion prices in [-0.00, 80.00] $/MWh; max congested-hour bus spread 80.00 $/MWh PASS
METRIC lmp_spread_max_usd_per_mwh 80
  C17 deterministic replay                         objective delta 0.0e+00 USD, dispatch delta 0.0e+00 MW PASS
METRIC replay_objective_delta_usd 0.0e+00
METRIC replay_dispatch_max_abs_delta_mw 0.0e+00
  C18 curtailment monotone in installed PV         multipliers 0.5, 1, 1.5, 2 -> rates 0.0425, 0.2467, 0.3403, 0.3985 PASS
METRIC sweep_pv_multipliers 0.5/1/1.5/2
METRIC sweep_curtailment_rates_nobess 0.0425/0.2467/0.3403/0.3985
METRIC sweep_curtailment_rates_bess 0.0000/0.1757/0.2930/0.3630
  C19 edge: disconnected bus rejected              dropping branch 17-18 raises TopologyError before any solve PASS
  C20 edge: duplicate bus name rejected            DuplicateNameError raised before components reach PyPSA PASS
  C21 edge: NaN profile rejected                   NaN injected into the solar profile raises ProfileError PASS
  C22 edge: zero-load night case                   zero load -> zero flow, zero cost, no crash PASS
  C23 edge: BESS empty at horizon start            non-cyclic store with e_initial 0 solves; SOC stays in [0, 3] MWh PASS
  C24 edge: must-take over-generation flagged INFEASIBLE status surfaced as a flag, not a crash; scenarios avoid it by allowing curtailment (documented design) PASS
  C25 cost decomposition audit                     objective == sum(marginal_cost x dispatch) within 4.5e-13 USD PASS
METRIC cost_decomposition_max_err_usd 4.5e-13
  C26 figures written                              4 PNG files in docs/img/ PASS
METRIC figures_written 4

26/26 checks passed
figures written to docs/img/ (4 PNG files)
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (docs/pytest.log). The 70 tests check the published
bus/branch/load tables and totals, radial-tree validation, rating arithmetic,
profile shapes and validation, the small two-bus hand case, BESS energy
ledger and efficiencies, LP balances and cost decomposition, curtailment and
LMP extraction, scenario behavior, replay determinism, and edge cases
including disconnected topology, duplicate names, NaN profiles, zero load and
must-take infeasibility.

```
$ python3 -m pytest -v   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pypsa 1.4.0, pandas 3.1.2, highspy 1.16.1, linopy 0.10.1, pytest 9.0.2
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/27-pypsa
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 70 items

tests/test_build_edge.py ..............                                  [ 20%]
tests/test_feeder_data.py .............                                  [ 38%]
tests/test_opf_scenarios.py ...................                          [ 65%]
tests/test_profiles.py .............                                     [ 84%]
tests/test_twobus.py ...........                                         [100%]

============================= 70 passed in 11.16s ==============================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). Six mutants, one
per safeguard: thermal line limits, voltage-band diagnostic, BESS, BESS
degradation pricing, solar-profile shape, and seed hygiene. Crashes are
reported separately and do not count as caught; the failing-probe lists are
empirical.

```
$ python3 tools/negative_gate.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8, pypsa 1.4.0, pandas 3.1.2, highspy 1.16.1, linopy 0.10.1, pytest 9.0.2
IEEE 33-bus PyPSA feeder 27 - negative gate (each mutant breaks one safeguard)
baseline: all probes pass
  line_limit_relaxed   line rating multiplier 1.5 -> 15.0 (thermal limits never bind) caught      failing: P1
  voltage_flat         post-OPF voltage estimate flattened to 1.0 pu (band diagnostic blind) caught      failing: P2
  bess_removed         BESS components dropped from S2/S3 (curtailment relief gone) caught      failing: P3
  degradation_zeroed   BESS degradation cost 10 -> 0 $/MWh (throughput unpriced)  caught      failing: P4
  pv_flattened         solar profile flattened to a constant 0.45 (shape safeguard blind) caught      failing: P5
  seed_forbidden       profile seeds moved into the forbidden 8090-8099 block     caught      failing: P6
6/6 mutants caught
exit code 0
```

## Standards (shape only)

The IEEE 33-bus feeder provides the published radial benchmark shape and the
Baran-Wu branch/load table. ANSI C84.1 Range A provides the 0.95-1.05 pu
voltage-band shape used in a diagnostic plot; it is not a compliance test.
IEEE 1547-style thinking shapes the unity-power-factor DER assumption. This
project does not claim ANSI, IEEE 1547, interconnection, planning-standard or
utility-practice compliance, and no performance, reliability, safety or
investment recommendation is made.

## Design notes and limitations

- The OPF is PyPSA's **linear transport model**, not a full AC optimal power
  flow. It enforces active-power nodal balance and branch flow limits; it
  does not enforce voltage magnitudes, reactive power or impedance-based
  flow equations. The published `r`/`x` values are retained for the voltage
  and loss estimates, not used as LP flow constraints.
- Line ratings are an assumption: `s_nom = max(1.0 MVA, 1.5 x base-case
  apparent flow)`. The benchmark supplies topology, impedance and load, but
  no ampacities. No real feeder rating or upgrade decision follows.
- Voltage values are deterministic dist-flow estimates with flat 1.0 pu
  slack, downstream reactive load and no DER reactive support. The S0
  estimate 0.918961 pu at bus 18 is deliberately distinguished from the
  published AC result 0.9131 pu.
- Losses are flat-voltage `I^2R` estimates of the LP flows, with each
  branch's flow paired to its own published resistance. The LP itself is
  lossless; the estimate is not an AC power-flow loss result.
- LMPs are dual prices of the linear model under its branch-limit and
  interchange assumptions. They are not market settlements or tariff prices.
- "100% renewable penetration" is generation energy divided by load energy
  over the day. S3 still imports 12.2382 MWh because surplus generation in
  other hours cannot be moved through the export cap, network limits and
  battery without curtailment.
- The load, solar, wind, prices, DER siting and BESS sizing are synthetic
  design shapes. Headline seeds 8130/8131 are outside the forbidden design
  block 8090-8099, and the load shape itself is deterministic.

## Credits

Author: Shon Zinger. AI assistance: Claude (Anthropic) - one background
session drafted the package and validation driver; the main session audited
that draft, completed requirements and README, generated the evidence logs,
and will run fresh-context review before the project is considered verified.
Everything is simulated; "(simulated, open source)" applies throughout.
