# 95 - Relay-feedback PID autotuner (Astrom-Hagglund, synthetic process)

## In plain words

**How can a heating controller tune itself when the heater responds slowly?**

1. The test switches a simulated heater between two power levels as temperature crosses the target.
2. Once the oscillation settles, the program measures its height and period and uses those measurements to calculate feedback gains.
3. Apply the resulting settings to a temperature change. Compare overshoot and settling time to judge whether faster heating comes with excessive oscillation.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#95)**

[![Relay-based PID tuning · Ziegler–Nichols and Tyreus–Luyben · Time (min)](../docs/motion/95.gif)](https://shonzinger-spec.github.io/ee-portfolio/#95)

## Simulation output

![Step responses with Ziegler–Nichols and Tyreus–Luyben tuning](docs/img/step_comparison.png)

## Design and test details

- **What it is:** a program that tunes a PID controller without knowing anything about the process it controls: it deliberately bangs the heater between two levels (a relay), waits for the resulting oscillation to settle into a steady limit cycle, measures the oscillation's amplitude and period, and from those two numbers computes tuned PID terms - the classic Astrom-Hagglund relay-feedback autotuning method that industrial temperature controllers run at the push of a button.
- **Why it matters:** tuning a PID by hand means guessing three constants against a process whose gain, time constant and dead time are unknown and possibly drifting. The relay test finds the one operating point every control engineer cares about - where the loop oscillates at 180 degrees of phase lag - with a single automated experiment, no process model required. Doing it wrong (wrong relay bias, missing hysteresis, half the period) either never oscillates, chatters the actuator to death on a noisy transmitter, or hands the loop a detuned set of constants that look plausible.
- **What was done:** I built the whole chain in Python - an exact discrete FOPDT heating process (K 5 degC/%, tau 120 s, dead time 15 s, ZOH difference equation + delay ring buffer; an SOPDT variant for the fast-process case) with the analytic ultimate point derived from the hysteresis-corrected phase condition; a hysteresis relay (amplitude +/-3 % about the 10 % operating-point bias, hysteresis 0.2 degC) with limit-cycle detection (7-cycle amplitude drift 0.009 %), ultimate-gain extraction Ku = 4h/(pi*a) and period from interpolated upward crossings; the Ziegler-Nichols and Tyreus-Luyben rules; and a positional PID with anti-windup and derivative-on-measurement proven on closed-loop 50 -> 60 degC step tests. It is tested the way a validation engineer would: a 12-check scripted validation, 25 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** the relay test identifies Pu = 62.6 s against the analytic 60.9 s (**2.85 % error**) and Ku = 1.96 against the analytic 2.49 - the 21 % gap is the KNOWN describing-function harmonic bias (the dead-time-flattened cycle is not sinusoidal, so the peak-to-peak amplitude exceeds the fundamental; disclosed as a metric, not hidden). The Tyreus-Luyben loop overshoots **2.2 %** with zero steady-state error while the Ziegler-Nichols loop overshoots **40.4 %** and settles in 187 s - the textbook contrast between the aggressive and gentle rules, measured. With transmitter noise at 0.15 degC the hysteresis sized to 4 sigma keeps the relay to 34 switches (clean: 16) and Ku within 19.7 % of its own analytic point, and halving the relay amplitude re-identifies its own analytic point to 23.6 % - the method, not the number, is what is invariant.
- **Try it:** `python3 main.py`

Everything is simulation. The process, transmitter noise and heater limits are assumptions made for this project so the example has something to tune; no plant was built, no controller firmware exists here, and nothing is a compliance or safety claim about any real product.

| Item | Value |
|---|---|
| Process | FOPDT K 5.0 degC/%, tau 120 s, dead time 15 s (150 samples), dt 0.1 s: exact ZOH lag + delay ring buffer; y(0) = 50 degC, heater span 0-100 % |
| Analytic point | atan(w*tau) + w*theta + asin(eps/a) = pi solved by bracketed root-finding; eps -> 0 recovers the classic -180 deg crossing; hysteresis moves the point to lower frequency (smaller Ku, longer Pu) |
| Relay | amplitude h = +/-3 %, hysteresis eps = 0.2 degC, bias 10 % (= y_sp/K, without it the band is unreachable), limit cycle: amplitude 1.945 degC, 7 cycles, drift 8.6e-5 (tol 2 %) |
| Identification | Pu 62.6 s vs 60.9 analytic (2.85 %); Ku 1.964 vs 2.485 analytic (21.0 % - describing-function harmonic bias, disclosed; fundamental amplitude 1.54 degC vs measured peak-to-peak 1.945) |
| Rules | Ziegler-Nichols: Kp 1.178, Ti 31.3 s, Td 7.83 s; Tyreus-Luyben: Kp 0.893, Ti 137.7 s, Td 9.94 s |
| ZN loop | 50 -> 60 degC step: overshoot 40.4 %, settles in 187 s, final 500 s inside the 0.5 % band; heater peaks at 27.4 % (never saturates) |
| TL loop | overshoot 2.24 %, zero steady-state error, settles in 190 s - the gentler rule, measured |
| Robustness | sigma 0.15 degC with eps = 4 sigma: 34 switches vs 16 clean (no chatter), Ku 19.7 % from its own analytic point; h/2 run re-identifies its own point to 23.6 %; fast process (K 2, tau 30 s, theta 4 s) to 24.8 % |
| Edge cases | 8/8 invalid configs raise ValueError; unconverged relay tests (no bias, too short) end in an honest unconverged flag, never a fabricated (Ku, Pu); deterministic (noise seed 9501 only) |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or data files are needed.

```
pip install -r requirements.txt
python3 main.py                  # 12 checks, metrics, figures in docs/img/  (~3 s)
python3 -m pytest                # 25 unit and regression tests  (~4 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~15 s)
```

The library on its own:

```python
from relay_tuner import (ProcessConfig, RelayTestConfig, run_relay_test,
                         tuning_rules, closed_loop_step_test, PIDConfig)

proc, test = ProcessConfig(), RelayTestConfig()
res = run_relay_test(proc, test)
zn, tl = tuning_rules(res.ku, res.pu_s)
m = closed_loop_step_test(proc, PIDConfig(kp=tl.kp, ti_s=tl.ti_s,
                                          td_s=tl.td_s, dt_s=proc.dt_s))
print(f"TL overshoot {m.overshoot_percent:.1f}%")
```

## Engineering why

Three physical facts shape the method, and each one is pinned by a check. First, a symmetric relay CANNOT be centred on the operating point by itself: it outputs bias-plus-minus-h, and without the bias the heater's two levels are +/-3 % -> a process that settles at +/-15 degC while the measurement band sits at 50 degC - the cycle never forms (M8 fails on the honest unconverged flag). Second, the describing function Ku = 4h/(pi*a) assumes a sinusoid, and the dead time flattens the real cycle: the measured peak-to-peak (1.945 degC) exceeds the fundamental amplitude (1.54 degC) by exactly the harmonic content, so Ku reads 21 % low against the exact phase-condition value - a property of the method, quantified as a metric and disclosed in the tolerance instead of tuned away. Third, the hysteresis is a chattering guard with a cost: it adds asin(eps/a) of loop phase, moving the identified point to lower frequency, which is why the analytic comparison solves the CORRECTED condition and why the hysteresis must be sized above the transmitter noise (4 sigma here: 34 switches vs 16 clean - E01) rather than left at whatever the commissioning engineer typed.

The two rule families then show what "tuned" means: Ziegler-Nichols buys speed with a 40 % first overshoot that still settles (187 s), Tyreus-Luyben halves the gain, doubles the integral time and lands at 2.2 % overshoot with the same zero offset - R02 measures exactly that trade on the same process, same step, same discretisation.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-14 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-14, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
[1] Relay feedback test (Astrom-Hagglund)
  M01 sustained limit cycle established                    7 cycles, drift 0.0% (tol 2%), converged True  PASS
[2] Ultimate point identification
  M02 ultimate gain matches analytic (DF bias disclosed)   Ku 1.964 vs analytic 2.485 (21.00%, lim 25% - DF bias) PASS
  M03 ultimate period matches analytic                     Pu 62.6 s vs analytic 60.9 s (2.85%, lim 8%)   PASS
[3] Tuning rules (Ziegler-Nichols, Tyreus-Luyben)
  M04 Ziegler-Nichols terms follow the rule                Kp 1.178 = 0.6*Ku, Ti 31.3 s, Td 7.8 s         PASS
  M05 Tyreus-Luyben terms follow the rule                  Kp 0.893 = Ku/2.2, Ti 137.7 s, Td 9.9 s        PASS
[4] Closed-loop step tests (50 -> 60 degC)
  R01 ZN loop aggressive but decaying and settling         overshoot 40.4 % (window 15-45), final 500 s within 50 mm span: True PASS
  R02 TL loop gentler than ZN and stable                   TL overshoot 2.2% < ZN 40.4%, steady err 0.000 degC PASS
  R03 TL overshoot within industrial band                  overshoot 2.2 % (lim 20)                       PASS
[5] Robustness (noise, relay sizing, fast process)
  E01 hysteresis >= 4 sigma prevents chatter under noise   switches 34 vs clean 16 (lim 2x+4); Ku vs own analytic 19.7% (lim 25% DF bias) PASS
  E02 h/2 run matches its own analytic point               h/2: Ku 1.799 vs its analytic 2.355 (23.59%, lim 25%) PASS
  E03 fast process (tau 30 s, theta 4 s) identified        Ku 4.096 vs analytic 5.448 (24.81%, lim 25% - DF bias) PASS
  V01 invalid configurations rejected                      8/8 raised ValueError

12/12 checks passed
```

### Unit and regression tests

`python3 -m pytest` (docs/pytest.log): 25 tests across process exactness (steady-state gain, tau with dead-time offset, delay buffer, S-shaped SOPDT), the analytic phase condition, relay hysteresis transitions, extraction accuracy and determinism, PID action signs (no derivative kick), integral clamping, and the tuning-rule formulas.

```
tests/test_pid_tuner.py::test_proportional_action_sign PASSED            [  4%]
tests/test_pid_tuner.py::test_no_derivative_kick_on_setpoint_change PASSED [ 12%]
tests/test_process.py::test_analytic_ultimate_satisfies_phase_condition PASSED [ 56%]
tests/test_process.py::test_analytic_ultimate_hysteresis_lowers_frequency PASSED [ 60%]
tests/test_relay.py::test_period_accuracy PASSED                         [ 76%]
tests/test_relay.py::test_max_time_flags_unconverged PASSED              [ 92%]
============================== 25 passed in 3.34s ==============================
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log): each mutant breaks exactly one safeguard and must be caught by at least one FAILING check (a crash is reported separately and does not count).

```
baseline: all checks pass
  M1   Ku formula halved (2h/(pi*a))                        caught      failing: M02, E01, E02, E03
  M2   period reported as half period                       caught      failing: M03, R01
  M3   heater bias at half the holding level                caught      failing: M01, M02, M03, M04, M05, R01, R02, R03, E01, E02, E03
  M4   relay hysteresis removed (eps = 0)                   caught      failing: E01
  M5   Ziegler-Nichols constants scrambled                  caught      failing: M04
  M6   Tyreus-Luyben constants scrambled                    caught      failing: M05
  M7   derivative term unwired in the applied PID           caught      failing: R01
  M8   relay bias omitted (process never reaches band)      caught      failing: M01, M02, M03, M04, M05, R01, R02, R03, E01, E02, E03

8/8 mutants caught
```

### Figures

| Figure | Shows |
|---|---|
| `docs/img/relay_test.png` | the limit cycle: process value with the hysteresis band, and the relay output |
| `docs/img/extraction_zoom.png` | the last three cycles where amplitude and period are measured |
| `docs/img/step_comparison.png` | Ziegler-Nichols vs Tyreus-Luyben closed-loop step response and heater output |

## Project layout

```
relay_tuner/process.py     FOPDT/SOPDT discrete processes + analytic ultimate + hysteresis relay
relay_tuner/relay.py       relay feedback test: limit-cycle detection, Ku/Pu extraction
relay_tuner/pid.py         positional PID: anti-windup, derivative-on-measurement, clamps
relay_tuner/tuner.py       Ziegler-Nichols + Tyreus-Luyben rules, closed-loop step metrics
main.py                    12-check validation, metrics, figures
tools/negative_gate.py     8 mutants vs the checks
tests/                     25 pytest unit/regression tests
docs/                      logs (pytest, main_py, negative_gate) + figures
```

*(simulated, open source)*
