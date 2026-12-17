# 15 - EEG alpha-wave neurofeedback isolator (synthetic sessions)

## In plain words

**When is an apparent increase in brain-wave activity actually a bad recording?**

1. A synthetic EEG mixes several rhythms with background noise, blinks and electrode faults.
2. The processor measures energy in the alpha band and checks whether artifacts make the window unreliable.
3. Compare a clean increase in alpha with a contaminated window. Withholding a score distinguishes missing evidence from a low relaxation estimate.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#15)**

[![EEG alpha rhythm · O1 electrode · Time (s)](../docs/motion/15.gif)](https://shonzinger-spec.github.io/ee-portfolio/#15)

## Simulation output

![Filter response](docs/img/filter_response.png)

![Cohort rates](docs/img/cohort_rates.png)

![Edge cases](docs/img/edge_cases.png)

![Multichannel trace](docs/img/multichannel_trace.png)

## Design and test details

- **What it is:** a program that simulates 10-electrode EEG recordings of a person alternating between eyes-open and eyes-closed rest, plus the real-time signal processing that turns the 8-12 Hz alpha rhythm into a "relaxation" alert - the loop a consumer neurofeedback headband runs.
- **Why it matters:** alpha power over the occipital lobe rises within a couple of seconds of closing the eyes (the Berger effect) and collapses when attention returns. Isolating that band while ignoring blinks, mains hum, dead electrodes and drowsiness is the whole engineering problem of consumer EEG.
- **What was done:** I built the whole chain in Python - a synthetic cortex (delta/theta/alpha/beta oscillators with a common source, 1/f background, blink artefacts, mains, electrode faults), a strictly causal filter network (50/60 Hz notches, order-8 Butterworth 8-12 Hz band-pass), a rolling RMS envelope fused with posterior weights, quality gates that withhold the verdict instead of guessing, a dwell + hysteresis alert state machine, and a threshold calibrated on one synthetic cohort and evaluated on a held-out one. It is tested like a validation engineer would: a 32-check scripted validation, 64 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** on 12 held-out synthetic sessions, the calibrated threshold flags relaxation on 82.2% of the scored eyes-closed time (2859/3477 hops) at a 4.5% false-alarm rate during eyes-open (88/1976 hops), the rates hold at 30/60/120 s session lengths, the first alert lands 2.65 s after the eyes close inside a 2.83 s physics budget, and every fault condition - blink storm, mains, dead channel, pop, saturation, drift, drowsiness - ends in a named flag or a withheld verdict, never in a silently wrong "relaxation".
- **Try it:** `python3 main.py`

A Python engine for a 10-electrode (10-20 subset) neurofeedback session on synthetic subjects. The physiology layer alternates 12 s eyes-open / 20 s eyes-closed blocks, drives alpha amplitude with a subject-specific Berger reactivity (x4.0-5.5), keeps theta and beta running, and sprinkles in Poisson blinks (120-260 uV at FP1/FP2) plus hardware faults. The signal chain is strictly causal - one forward pass, no future samples - because a real-time box cannot filtfilt; the price of the 6.5 Hz/13.9 Hz rejection is a 0.40 s group delay that the latency budget pays for explicitly. Quality gates watch the raw stream for blink contamination, flat or rail-pinned electrodes, slow impedance drift, out-of-range amplitude and isolated pop steps; any of them unscores the hop so the alert state machine never sees evidence the front end cannot support. The threshold maximises Youden's J on steady-state hops of cohort A and is frozen before cohort B is touched.

Everything is simulation. The subjects, the cortex model and every threshold are assumptions made for this project so the example has something to show; no hardware was built, no electrodes were placed on anyone, no human data was recorded, and nothing here is a clinical, regulatory or compliance claim about any real device.

| Item | Value |
|---|---|
| Recording model | 10 electrodes (FP1, FP2, F3, F4, C3, C4, P3, P4, O1, O2; 10-20 subset, FP1/FP2 = EOG pair), 250 Hz, 60 s standard sessions, ADC step 0.1 uV, rails +/- 8 mV, sensor noise 1.2-1.9 uV sd |
| Signal generator | delta/theta/alpha/beta oscillators (6 sinusoids per band, common-source mix kappa 0.45 for alpha), 1/f background (3.8-5.2 uV rms), Berger reactivity x4.0-5.5, occipital-dominant alpha, blinks 9-15/min x 120-260 uV at FP1/FP2 |
| Signal chain | causal 50/60 Hz notches (Q 30), causal order-8 Butterworth 8-12 Hz band-pass (6.5 Hz -50 dB, 13.9 Hz -39 dB, roll-off 111 dB/oct, group delay 0.40 s), rolling RMS 0.5 s window / 0.125 s hop, posterior-weighted fusion (O1/O2 dominant), settle 2.0 s |
| Alert logic | dwell 1.0 s engage / 0.25 s release, hysteresis 0.18 (thr_off = thr_on x 0.82), drowsy gate theta/alpha > 2.4 for 3.0 s; latency budget 3 x ring-up + window + dwell + hop = 2.83 s vs 2.65 s measured onset |
| Quality gates | blink contamination > 0.25 over 2.0 s withholds; flat < 0.6 uV sd; rail share > 0.30; drift pp > 70 uV / 5.0 s; raw std > 350 uV; isolated pop jump > 60 uV/sample, hold 2.0 s; mains ratio > 6 |
| Calibration study | 12 sessions per cohort; threshold = max Youden J on steady-state cohort A hops (transitions excluded from the fit, guard 2.5 s; floor = steady open p99.9 + 0.3 uV; steady FPR <= 0.02); fitted 4.42 uV (off 3.62 uV), J 0.830, d' 2.75, relax/open median ratio 3.15 (limit 1.8); validated on held-out cohort B |
| Simulated results | held-out cohort B: detection 2859/3477 scored relax hops (82.2%, limit 70%), false alarm 88/1976 scored eyes-open hops (4.5%, limit 10%); rates at 30/60/120 s - detection 0.83 / 0.82 / 0.86, false alarm 0.000 / 0.045 / 0.054 (binomial p 1.78e-40, 1.73e-31, 4.59e-41, Bonferroni alpha 0.017); max 11 alert toggles per 60 s session (limit 16) |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 32 checks, metrics, figures in docs/img/  (~2 min)
python3 -m pytest                # unit and regression tests  (~2 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~15 min)
```

The library on its own:

```python
import numpy as np
from eeg_alpha import AlphaEngine, EngineConfig, RollingRms, design_alpha_sos
from eeg_alpha import generate_session, sample_subject

subject = sample_subject(np.random.default_rng(1))
recording = generate_session(subject, 30.0, 1)            # 30 s, 10 channels, 250 Hz
engine = AlphaEngine(EngineConfig(), threshold_uv=4.42)   # calibrated: docs/main_py.log
for start in range(0, recording.n_samples, 31):           # 0.125 s blocks
    hop = engine.process_block(recording.data_uv[start:start + 31])
    if hop.scored and hop.alert:
        print(f"{hop.time_s:5.2f} s  relaxation alert (alpha envelope {hop.alpha_env_uv:.2f} uV)")
        break
# see main.py's configuration header for the full parameter set and seeds
```

## Engineering why

Selectivity and latency are bought with each other: an order-8 band-pass that puts -50 dB on the theta edge and -39 dB on the beta edge also delays the alpha envelope by 0.40 s, and the first alert cannot exist before 3 ring-up time constants plus one full RMS window plus the engage dwell - so the latency budget is stated as an equation and the measured onset (2.65 s vs 2.83 s budget) is a check, not a happy accident. The verdict treats every hop as guilty until the quality gates support it: a blink storm withholds 49% of its session's hops rather than showing "relaxation" through closed-lid artefacts, a popped electrode silences the verdict for 2.0 s while the IIR ring decays, and a drowsy subject's theta dominance is flagged instead of counted - because a neurofeedback box that says "relaxing" at a sleeping user has failed at its one job. That honesty costs specificity, and the cost is disclosed: every gate threshold is a tuning choice made on design seeds 8500-8509, the calibration never sees the metric's leniency (transitions are excluded from the fit but every scored hop counts in the rates), and the held-out cohort is what keeps the tuning honest.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-12 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
EEG alpha-neurofeedback engine 15 - main.py (synthetic sessions; simulation only, no hardware, no human data, no compliance claim)
Configuration
  recording: 10 electrodes (FP1, FP2, F3, F4, C3, C4, P3, P4, O1, O2; 10-20 subset, FP1/FP2 = EOG pair), 250 Hz, 60 s standard sessions, ADC step 0.1 uV, rails +/- 8 mV, sensor noise 1.2-1.9 uV sd
  generator: delta/theta/alpha/beta oscillators (6 sinusoids per band, common-source mix kappa 0.45 for alpha), 1/f background (3.8-5.2 uV rms), Berger reactivity x4.0-5.5, occipital-dominant alpha, blinks 9-15/min x 120-260 uV at FP1/FP2
  real-time chain: causal notches 50/60 Hz (Q 30), order-8 Butterworth 8-12 Hz, rolling RMS 0.5 s window / 0.125 s hop, posterior-weighted fusion (O1/O2 dominant), settle 2.0 s
  alert logic: dwell 1.0 s engage / 0.25 s release, hysteresis 0.18 (thr_off = thr_on x 0.82), drowsy gate theta/alpha > 2.4 for 3.0 s
  quality gates: blink contamination > 0.25 over 2.0 s withholds; flat < 0.6 uV sd; rail share > 0.30; drift pp > 70.0 uV / 5.0 s; raw std > 350 uV; isolated pop jump > 60 uV/sample, hold 2.0 s; mains ratio > 6
  cohorts: 12 sessions each; threshold = max Youden J on steady-state cohort A hops (transitions excluded from the fit, guard 2.5 s; floor = steady open p99.9 + 0.3 uV; steady FPR <= 0.02), evaluated on held-out cohort B; limits detection >= 0.7, false alarm <= 0.1
  seeds: thresholds and limits chosen on design seeds 8500-8509; cohort A 8511, cohort B 8550, sweep 8565/8575, edge cases 8516, model checks 8517, latency 8518 - reported results use no design seed

[1] Physiology and generator
  P01 band peaks inside their cores; 1/f background slope -1 delta 1.8 Hz (x2); theta 6.9 Hz (x6); alpha 8.8 Hz (x3); beta 21.5 Hz (x19); background PSD slope -1.05 (1/f ideal -1.00) PASS
METRIC bg_psd_slope -1.05052
  P02 Berger effect: alpha rises with eyes closed (O1)     eyes-closed/open amplitude ratio 3.84 vs model 3.59 (planted reactivity x4.4, limit 15%) PASS
METRIC berger_ratio_measured 3.83667
METRIC berger_ratio_model 3.59046
  P03 posterior alpha gradient and inter-channel correlation O1 8.2 > P3 3.5 > C3 1.6 > F3 1.4 uV; corr O1-O2 0.47, P3-P4 0.38, C3-C4 0.18, F3-F4 0.16, FP1-O2 0.23 (common source kappa 0.45, diluted by the independent background where the alpha gain is small) PASS
METRIC fp_o_alpha_corr 0.225987
  P04 blink artefact: >100 uV at FP1, frontal spread, sub-second FP1 depth 199 uV (>= 100), F4/FP1 0.32 (model gain 0.28), largest-blink width 0.20 s PASS
METRIC blink_amp_fp1_uv 198.6
  P05 same seed reproduces the recording bit-for-bit, new seed differs bit-identical re-run; new seed re-rolls everything PASS

[2] Filter network and real-time chain
  S01 alpha band-pass: flat centre, theta/beta edges rejected 10 Hz +0.0 dB (corners -3 dB); 6.5 Hz -50, 7 Hz -36, 13.9 Hz -39, 15 Hz -54 dB; roll-off 12->24 Hz 111 dB/oct PASS
METRIC bandpass_6p5_db -50.314
METRIC bandpass_13p9_db -39.0637
METRIC bandpass_rolloff_db_oct 110.549
METRIC bandpass_group_delay_s 0.401093
  S02 causal streaming equals batch; no output before the input blockwise sosfilt with carried state bit-identical to one batch call; impulse response starts exactly at the impulse (zero before) PASS
  S03 mains: notches surgical, detector quiet clean / fires on 50+60 notch 50/60 Hz -240/-240 dB (10 Hz -0.00); ratio clean 2.09 (< 3), +50 Hz 469977, +60 Hz 459033 (> 100) PASS
METRIC mains_ratio_clean 2.09256
METRIC mains_ratio_50hz 469977
  S04 rolling RMS hand-computed, window = 125 samples at 250 Hz RMS(const 3 uV) 3.000; RMS(2 uV sine) 1.414 (2/sqrt(2) = 1.414); window 125 samples PASS
METRIC rms_window_samples 125
  S05 first alert obeys the latency budget (ringup+window+dwell) measured onset 2.65 s after relax start; budget 3 x tau_g 0.40 + window 0.5 + dwell 1.0 + hop 0.125 = 2.83 s (+0.4 slack) PASS
METRIC alert_onset_lag_s 2.648
METRIC latency_budget_s 2.82828
  S06 state machine: dwell required, hysteresis holds, reset on gap 0.5 s blip -> no alert; engage after 1.0 s above thr_on; between thr_off/thr_on stays ON; release after 0.25 s below thr_off; unscored hop resets PASS

[3] Quality gates
  Q01 blink contamination estimator: fires on blinks, quiet stays 0 150 uV blink > 65 uV threshold: detected; 10 uV alpha tone: 0 blinks; hand fraction 50/500 = 0.10 PASS
  Q02 channel gates: flat electrode, rail pinning, amplitude range dead channel (sd < 0.6 uV) -> CHANNEL_OFF; rail share 1.0 -> SATURATED; 500 uV std > 350 uV -> AMPLITUDE_RANGE PASS
  Q03 impedance-proxy drift: ramp detected, real alpha does not fire 1500 uV/60 s ramp gives 5-s pp 125 uV (> 70); 30 s of eyes-closed alpha through the 0.5 Hz low-pass: pp 0.3 uV PASS
  Q04 pop detector: step fires isolated; blinks and 50 Hz stay quiet pop jump 1500 uV/sample isolated (limit 60); blink slope 5.2, 50 Hz slope 294 uV/sample -> no pop; all hops withheld for 2.0 s after a pop: True PASS

[4] Threshold calibration and cohort study
METRIC threshold_uv 4.41662
METRIC threshold_off_uv 3.62163
METRIC cal_youden_j 0.829937
METRIC cal_steady_tpr 0.829937
METRIC cal_steady_fpr 0
METRIC cal_dprime 2.75109
  C01 cohort A: threshold separates steady relax from eyes-open threshold 4.42 uV (off 3.62); steady TPR 0.830, FPR 0.000; medians 6.20 / 1.97 uV (ratio 3.15, limit 1.8); d' 2.75 PASS
METRIC cal_separation_ratio 3.14899
  C02 held-out cohort B: detection rate >= 0.7             2859/3477 scored relax hops alerted (82.2%); per-session min 0.50 PASS
  C03 held-out cohort B: false-alarm rate <= 0.1           88/1976 scored eyes-open hops alerted (4.5%); per-session max 0.05 PASS
METRIC cohortB_detection 0.822261
METRIC cohortB_false_alarm 0.0445344
METRIC cohortB_withheld_frac_mean 0.0611226
METRIC cohortB_switch_max 11
METRIC sweep_30s_detection 0.828767
METRIC sweep_30s_false_alarm 0
METRIC sweep_60s_detection 0.822261
METRIC sweep_60s_false_alarm 0.0445344
METRIC sweep_120s_detection 0.858562
METRIC sweep_120s_false_alarm 0.0540084
  C04 detection/false alarm hold at 30/60/120 s sessions   detection 0.83, 0.82, 0.86; false alarm 0.000, 0.045, 0.054 at 30/60/120 s (limits 0.7/0.12) PASS
  C05 each length's FA < 0.12 (binomial, Bonferroni 0.017) p 1.78e-40, 1.73e-31, 4.59e-41 (one-sided exact, alpha 0.05/3) PASS
METRIC bonferroni_alpha 0.0166667
  C06 reported seeds never used for tuning                 all report seeds outside the design block 8500-8509 PASS

[5] Edge cases and conditions (each: detectable condition + status flag)
  E01 eyes-open session: relaxation alert never engages    0 alert hops over 2 x 60 s eyes-open (threshold 4.42 uV above the steady eyes-open envelope) PASS
  E02 blink storm: BLINK flag, verdict withheld, no alert while blind status BLINK; withheld 49% of hops (contamination > 0.25); 220 BLINK hops; alert shown while withheld: 0 PASS
METRIC edge_blink_storm_withheld 0.487603
  E03 one dead electrode: CHANNEL_OFF, excluded, verdict continues status BLINK|CHANNEL_OFF; 7/8 scoring electrodes usable (C4 flat); withheld 5%; detection 0.70 (limit 0.65) PASS
METRIC edge_dead_channel_detection 0.695205
  E04 50/60 Hz mains: POWERLINE flagged, verdict kept, rates hold 50 Hz: det 0.81, FA 0.03, withheld 3%; 60 Hz: det 0.83, FA 0.05 (the notches protect the alpha band) PASS
  E05 electrode pop: ELECTRODE_POP, verdict withheld for the hold status BLINK|ELECTRODE_POP|IMPEDANCE_DRIFT|AMPLITUDE_RANGE; 17 POP hops; all hops withheld for 2.0 s after the 1500 uV step: True PASS
  E06 rail-saturated front end: SATURATED, verdict withheld status POWERLINE|BLINK|SATURATED|ELECTRODE_POP|IMPEDANCE_DRIFT|AMPLITUDE_RANGE; 240 SATURATED hops; no scored verdict after 31.5 s (rails pinned from 30 s) PASS
  E07 impedance drift: IMPEDANCE_DRIFT, verdict withheld once over limit status IMPEDANCE_DRIFT; 218 DRIFT hops; clean before the 30 s ramp onset: True; no verdict after 42 s (5-s pp = 800x5/30 = 133 uV > 70): True PASS
  E08 10 s session (< 20 s minimum): TOO_SHORT, nothing scored status TOO_SHORT; 0 of 81 hops scored, no verdict shown - too short for the dwell logic to mean anything PASS
  E09 drowsiness (theta dominance): DROWSY, never relaxation status DROWSY; 232 DROWSY hops; alert hops 0 (theta envelope 11.1 uV vs threshold 4.42 uV - theta leakage into 8-12 Hz must not count) PASS
METRIC edge_drowsy_alert_hops 0
  E10 alert stability: <= 16 toggles per 60 s session      max 11 alert toggles over 12 held-out sessions (dwell + hysteresis working; the schedule has 3 state changes) PASS

[6] Configuration validation
  V01 invalid configurations and parameters rejected       30/30 raised ValueError                        PASS

32/32 checks passed
figures written to docs/img/
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (docs/pytest.log). 64 tests with hand-computed assertions:
the Butterworth band-pass against its closed-form prototype, rolling-RMS ring
sequences, state-machine dwell/hysteresis transitions, every quality gate on
constructed rings, the Youden calibration on a hand-solvable hop distribution,
and the generator's faults and reproducibility.

```
$ python3 -m pytest -v   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/15-eeg-alpha
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 64 items

tests/test_analyze.py ..........                                         [ 15%]
tests/test_filters.py .........                                          [ 29%]
tests/test_metrics.py .......                                            [ 40%]
tests/test_physiology.py .........                                       [ 54%]
tests/test_quality.py .......                                            [ 65%]
tests/test_realtime.py ...........                                       [ 82%]
tests/test_synth.py ...........                                          [100%]

============================== 64 passed in 1.38s ==============================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). 8 mutants, one per safeguard; a crash
is reported separately and does not count as caught.

```
$ python3 tools/negative_gate.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
EEG alpha-neurofeedback engine 15 - negative gate (each mutant breaks one safeguard)
baseline: all checks pass
  M1   band-pass widened: 13.9 Hz edge no longer rejected   caught      failing: S01
  M2   rolling-RMS window 2 s instead of 0.5 s              caught      failing: S04, C04, C05, E09
  M3   engage dwell cut to one hop (0.125 s)                caught      failing: S06, E09, E10
  M4   quality gates always pass (verdict never withheld)   caught      failing: Q04, E03, E05, E06, E07
  M5   blink rejection removed (contamination always 0)     caught      failing: Q01, E02
  M6   calibrated threshold silently +1.5 uV                caught      failing: C02, C04, E03, E04, E10
  M7   mains detector blinded (ratio always 0)              caught      failing: S03, E04
  M8   drowsiness gate raised out of reach                  caught      failing: E09

8/8 mutants caught
exit code 0
```

## Standards (shape only)

The IFCN band definitions (delta < 4 Hz, theta 4-8 Hz, alpha 8-13 Hz, beta > 13 Hz) name the
oscillators and set the 8-12 Hz passband inside the alpha band with 1 Hz of guard; the 10-20
international system shapes which ten electrodes the synthetic cap carries and why FP1/FP2 are
the blink pair; IEC 60601-1-style thinking (patient-isolation first, leakage-current budgets,
rails that clip instead of injecting) shapes the front-end model. This project does not claim
compliance with any standard, and no clinical, diagnostic or neurofeedback performance is
claimed for any real device or person.

## Design notes and limitations

- Berger reactivity is the only brain-state mechanism modelled; real EEG also carries mu-rhythm
  suppression, frontal alpha variants and sleep-stage dynamics that this model ignores.
- The held-out detection rate 82.2% is a property of this model and schedule: every state
  transition costs the latency budget (~2.65 s) and the amplitude modulation dips some plateaus
  below threshold - the per-session minimum over cohort B was 0.50. A real neurofeedback product
  would tune this differently, not better.
- Blink artefacts are gaussian transients with a fixed spread profile; real EOG adds saccades,
  slow drift and lateral eye movement with different topographies.
- Gate thresholds (withhold at 25% blink contamination, 70 uV drift pp, 60 uV pop jump, 350 uV
  raw std) are disclosed tuning choices made on design seeds 8500-8509 and validated only on
  this model.
- The 10-electrode subset has no dedicated EOG leads: FP1/FP2 do double duty, which real
  recordings avoid.
- Cohorts are 12 sessions each - enough for the binomial evidence shown, far too few to say
  anything about a human population.

## Credits

Author: Shon Zinger. AI assistance: Claude (Anthropic) built the package, the validation script,
the tests and the negative gate; the lead session verified every number in this README against
the docs/*.log evidence and ran a fresh-context review before release. Everything is simulated;
"(simulated, open source)" applies throughout.
