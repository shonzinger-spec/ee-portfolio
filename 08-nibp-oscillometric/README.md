# 08 - Oscillometric Blood-Pressure (NIBP) Simulator and Analyzer (synthetic subjects)

## In plain words

**How can an arm cuff infer blood pressure from tiny pressure pulses?**

1. The model inflates and deflates a cuff around a simulated arm while each heartbeat adds a small oscillation to the pressure.
2. Filtering separates the pulses from the slow pressure change. The algorithm measures how pulse amplitude grows and falls as the cuff deflates.
3. The peak and points on either side give pressure estimates. Comparing them with the simulated subject’s known values exposes errors caused by noise or unusual pulse shapes.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#08)**

[![Oscillometric cuff pressure · Cuff pressure · Time (s)](../docs/motion/08.gif)](https://shonzinger-spec.github.io/ee-portfolio/#08)

![Oscillometric cuff pressure model output](docs/img/cuff_trace.png)

## Design and test details

- **What it is:** a program that simulates an automatic arm blood-pressure cuff measuring a simulated patient, plus the signal processing that turns the cuff's tiny heartbeat wobbles into systolic (SBP), mean (MAP) and diastolic (DBP) pressure.
- **Why it matters:** nearly every home and hospital blood-pressure monitor uses this oscillometric method. The hard parts are pulling a ~1 mmHg oscillation off a 165 mmHg deflation ramp, and knowing when *not* to show a number at all.
- **What was done:** I wrote the whole chain in Python - cuff pneumatics, a synthetic cardiovascular model, the filters, the reading algorithm and the monitor's safety state machine - and tested it the way a validation engineer would: a 27-check scripted validation, 70 unit and regression tests, and 7 deliberately broken versions of the method that the checks must catch.
- **Headline result:** on 85 held-out synthetic subjects, all three pressures read within +/-1.7 mmHg mean error and 6.5 mmHg SD - inside the ISO-shaped limits of 5 and 8 mmHg - and every fault condition (motion, weak pulse, leak, kinked hose, runaway pump) ends in a status flag or an abort, never in a silently wrong number.
- **Try it:** `python3 main.py`

A Python engine for the complete automated cuff cycle (inflate to 165 mmHg, hold, servo-bleed at 3 mmHg/s, exhaust) on synthetic subjects. The cuff is a pneumatic model (air + bladder-wall compliance, pump, servo bleed valve, tissue creep); each subject has an arterial pressure waveform with respiration, heart-rate variability and optional ectopy, and an asymmetric arterial-compliance curve that produces the oscillometric envelope. The signal chain removes a 1 s median baseline, band-passes 0.5-8 Hz, takes the Hilbert envelope, re-expresses it against pressure, finds the Maximum Oscillation Amplitude (MOA) and reads MAP at the peak and SBP/DBP at fitted characteristic ratios. The ratios are fitted on one synthetic cohort and evaluated on a held-out second cohort, following the shape of the ISO 81060-2 accuracy study. The monitor is a state machine with the safety behaviour of IEC 80601-2-30 in shape: overpressure stop, maximum cycle time, inflation timeout, leak and kinked-hose supervision, one re-inflation when the first cycle fails to occlude the artery, and status flags that withhold the reading whenever the envelope cannot support one.

Everything is simulation. The subjects, the cuff and every threshold are assumptions made for this project so the example has something to show; no hardware was built, no patient or clinical data was used, and nothing here is a clinical, regulatory or compliance claim about any real device.

| Item | Value |
|---|---|
| Cuff model | bladder 400 mL, total compliance C(P) = wall (stiffening with pressure) + air (Boyle's law), pump 26 mL/s, servo bleed valve (feedforward + integral trim, equation 18), tissue creep 3 mL over tau 6 s, mechanical relief 330 mmHg independent of software |
| Subjects | SBP 95-175 mmHg, pulse pressure 42 +/- 8, respiration 0.2-0.33 Hz on the beat extremes and RR (RSA), RR jitter, arm-tissue offset c0 +/- 6 mmHg, arterial compliance: asymmetric logistic (steep collapse, soft opening) + small-vessel recruitment; ectopy every 3rd beat as an option |
| Signal chain | 1 s median baseline, 4th-order Butterworth 0.5-8 Hz band-pass (SOS, zero phase), Hilbert envelope, 0.7 Hz low-pass, then 1 mmHg pressure bins (median per bin, Savitzky-Golay 25 bins order 3) |
| Reading method | MOA = envelope peak; MAP = peak + fitted offset; SBP/DBP = crossings at fitted ratios R_SBP / R_DBP walking the envelope from the peak (equations 15-17) |
| Accuracy study | 85 synthetic subjects per cohort (the ISO 81060-2 minimum for a real study); ratios + MAP offset fitted on cohort A (seed 8101), evaluated on held-out cohort B (seed 8102); limits \|mean\| <= 5 mmHg, SD <= 8 mmHg per pressure; 9 reference-pressure bands; per-pressure t-tests Bonferroni-corrected at 0.05/3 |
| Safety behaviour | software overpressure stop at 300 mmHg (pump relay + exhaust solenoid) with a mechanical relief at 330; max cycle time 120 s; inflation timeout 20 s; deflation rate supervision (abort on > 6 mmHg/s, or < 1.2 mmHg/s confirmed for 8 s); one re-inflate to target + 60 mmHg (cap 280) when the first cycle never occluded |
| Simulated results | held-out cohort B (85/85 readings): SBP +1.65 +/- 6.48 mmHg, MAP +0.85 +/- 6.07, DBP +0.27 +/- 6.53 (mean +/- SD, reading - truth); worst of 9 pressure bands \|mean\| 2.75 mmHg; pooled RMS 6.42 mmHg with fitted ratios vs 7.77 with the textbook 0.55/0.85; repeat-measurement SD 1.02 / 2.73 / 1.43 mmHg over 15 seeds |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 27 checks, metrics, figures in docs/img/  (~90 s)
python3 -m pytest                # unit and regression tests  (~4 s)
python3 tools/negative_gate.py   # the checks against 7 broken versions of the method (~9 min)
```

The library on its own:

```python
import numpy as np
from nibp_sim import CharacteristicRatios, MonitorConfig, NibpMonitor, Subject

monitor = NibpMonitor(MonitorConfig(ratios=CharacteristicRatios(0.36, 0.67, -1.1)))
subject = Subject(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0, pulse_volume_ml=7.0)
result = monitor.run(subject, seed=8105)
print(result.sbp_mmhg, result.map_mmhg, result.dbp_mmhg, result.status)
```

## Engineering why

An oscillometric monitor is only as honest as what it does when it cannot measure, so the engine treats every reading as guilty until the envelope supports it: motion-masked deflations, weak pulses, leaks, kinked hoses and cuffs that never occluded all end in a withheld reading plus a status flag instead of a guess. The characteristic ratios are the method's real unknowns - this model's envelopes are asymmetric enough that the textbook 0.55/0.85 constants cost 21 % more RMS error (7.77 vs 6.42 mmHg) than ratios fitted on the model's own tuning cohort, which is why the study fits on cohort A and validates on a held-out cohort B. The safety stops sit where a real monitor's do - a software comparator at 300 mmHg backed by a purely mechanical relief at 330, an inflation timeout that catches a leak bleeding as fast as the pump fills, and rate supervision that needs two consecutive windows before aborting - and the negative gate breaks each layer separately to prove a check notices.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-12 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
NIBP oscillometric analyzer 08 - main.py (synthetic subjects; simulation only, no hardware, no compliance claim)
Configuration
  sampling 50 Hz; sensor noise 0.2 mmHg sd, ADC step 0.1 mmHg
  cuff: bladder 400 mL, pump 26 mL/s, bleed valve max 0.2 mL/(s mmHg), tissue creep 3 mL over tau 6 s; target 165 mmHg, bleed 3 mmHg/s, bleed stop 28 mmHg
  safety (IEC 80601-2-30 shape): overpressure stop 300 mmHg (mechanical relief 330), max cycle time 120 s, inflation timeout 20 s
  AC chain: median baseline 1 s, band-pass 0.5-8.0 Hz order 4 (Butterworth SOS, zero phase), Hilbert envelope, 0.7 Hz low-pass; pressure bins 1 mmHg, Savitzky-Golay 25 bins order 3
  conditions: motion burst >= 5 mmHg or spike >= 8x local (>= 1 mmHg), blank above 35% excluded; weak pulse MOA < 0.35 mmHg; arrhythmia: 15% of beat intervals off by > 30%; hypotension MAP < 60 mmHg; occlusion: envelope median > 0.30 mmHg in the first 2 s of deflation -> re-inflate to target + 60 mmHg (once, cap 280 mmHg)
  cohorts: 85 synthetic subjects each (ISO 81060-2 asks >= 85 in a real study); ratios + MAP offset fitted on cohort A (seed 8101), validated on cohort B (seed 8102)
  limits (ISO 81060-2 shape): |mean error| <= 5 mmHg and SD <= 8 mmHg per pressure; repeat-measurement SD <= 3 mmHg (15 repeats)
  seeds: thresholds chosen on design seeds 8090-8099; cohort A 8101, cohort B 8102, edge cases 8103, repeats 8104, model checks 8105 - reported results use no design seed

[1] Cuff pneumatics and arterial model
  C01 volume pulse -> dP = dV / C_total(P), 3 pressures    worst relative error 1.2e-14 (limit 0.02)    PASS
METRIC cuff_dv_dp_worst_rel_err 1.15463e-14
  C02 inflation: measured rate vs pump and C(P)            29.9 mmHg/s (30 +/- 6); inflate 5.60 s vs 5.58 s predicted PASS
METRIC inflation_rate_mmhg_s 29.8544
METRIC inflation_time_sim_s 5.6
METRIC inflation_time_predicted_s 5.57781
  C03 servo bleed holds 3.0 +/- 0.25 mmHg/s                4-s chunk rates 2.92 to 3.11 mmHg/s (60 mmHg up) PASS
METRIC servo_rate_min_mmhg_s 2.92231
METRIC servo_rate_max_mmhg_s 3.11451
  C04 arterial waveform extremes = beat SBP/DBP            worst extreme error 0.18 mmHg (limit 0.5, respiration slope); mean RR 0.847 s (70.8 bpm vs 72) PASS
METRIC waveform_extreme_err_mmhg 0.176107
  C05 model envelope peak tracks MAP (pre-fit property)    peak - MAP: mean -2.52 mmHg, worst |10.06| = 0.21 x PP (limit 0.25 x PP), 12 subjects PASS
METRIC envelope_peak_map_mean_mmhg -2.52399
METRIC envelope_peak_map_worst_mmhg 10.0604

[2] Signal chain
  C06 band-pass: flat pass-band, respiration and alias rejected ripple 0.18 dB (0.7-3 Hz), 0.25 Hz -25.6 dB, 20 Hz -61.8 dB PASS
METRIC bandpass_ripple_db 0.177874
METRIC bandpass_resp_db -25.6481
METRIC bandpass_alias_db -61.8261
  C07 Hilbert envelope of a known AM tone                  max relative error 2.5e-04 (limit 0.03)      PASS
METRIC hilbert_am_tone_err 0.000249161
  C08 pressure binning + MOA on a constructed envelope     peak 95.22 (95.40); crossings 126.0/79.4 vs 126.1/79.4 PASS
METRIC constructed_moa_err_mmhg 0.179055
  C09 repeat measurements (15 seeds): SD of readings       SD 1.02 / 2.73 / 1.43 mmHg (SBP/MAP/DBP, limit 3) PASS
METRIC repeat_sd_sbp_mmhg 1.02164
METRIC repeat_sd_map_mmhg 2.73377
METRIC repeat_sd_dbp_mmhg 1.42533

[3] Accuracy study (ISO 81060-2 shape, synthetic subjects)
  C10 ratio fit describes its own cohort (A)               R_SBP 0.363, R_DBP 0.674, offset -1.11 mmHg, RMS 6.41 (limit 7) PASS
METRIC fit_ratio_sbp 0.362983
METRIC fit_ratio_dbp 0.674068
METRIC fit_map_offset_mmhg -1.10719
METRIC fit_residual_rms_mmhg 6.41125
      info: typical fixed ratios are ~0.55 SBP / ~0.85 DBP; the fit on this model's envelopes gives 0.36 / 0.67 - same asymmetry (low side heavier), different values, which is why makers fit them to their own data
METRIC cohortB_sbp_mean_err_mmhg 1.6523
METRIC cohortB_sbp_sd_err_mmhg 6.47799
METRIC cohortB_sbp_t_pvalue 0.0210353
      info: SBP: mean +1.65 mmHg, SD 6.48 mmHg over 85/85 readings; H0 mean = 0: p 0.021 (Bonferroni alpha 0.05/3 = 0.0167)
METRIC cohortB_map_mean_err_mmhg 0.853842
METRIC cohortB_map_sd_err_mmhg 6.06875
METRIC cohortB_map_t_pvalue 0.198133
      info: MAP: mean +0.85 mmHg, SD 6.07 mmHg over 85/85 readings; H0 mean = 0: p 0.198 (Bonferroni alpha 0.05/3 = 0.0167)
METRIC cohortB_dbp_mean_err_mmhg 0.266404
METRIC cohortB_dbp_sd_err_mmhg 6.53248
METRIC cohortB_dbp_t_pvalue 0.707874
      info: DBP: mean +0.27 mmHg, SD 6.53 mmHg over 85/85 readings; H0 mean = 0: p 0.708 (Bonferroni alpha 0.05/3 = 0.0167)
  C11 cohort B SBP: |mean| <= 5 mmHg, SD <= 8 mmHg         mean +1.65, SD 6.48                          PASS
  C12 cohort B MAP: |mean| <= 5 mmHg, SD <= 8 mmHg         mean +0.85, SD 6.07                          PASS
  C13 cohort B DBP: |mean| <= 5 mmHg, SD <= 8 mmHg         mean +0.27, SD 6.53                          PASS
METRIC cohortB_sbp_band_95_119_mean 2.26092
METRIC cohortB_sbp_band_120_144_mean 2.74559
METRIC cohortB_sbp_band_145_174_mean 0.00907395
METRIC cohortB_map_band_63_89_mean 1.33409
METRIC cohortB_map_band_91_117_mean 1.47513
METRIC cohortB_map_band_117_144_mean -0.209715
METRIC cohortB_dbp_band_47_75_mean 0.993101
METRIC cohortB_dbp_band_75_102_mean 1.75028
METRIC cohortB_dbp_band_103_132_mean -1.86794
  C14 no pressure band biased beyond 5 mmHg (9 bands)      worst band |mean| 2.75 mmHg (limit 5); min per-pressure p 0.021 vs Bonferroni 0.0056 PASS
  C15 fitted ratios beat the textbook ratios on cohort B   RMS 6.42 mmHg fitted vs 7.77 textbook (0.55/0.85, no offset) PASS
METRIC cohortB_rms_fitted_mmhg 6.4179
METRIC cohortB_rms_textbook_mmhg 7.77092
  C16 held-out seeds never used for tuning                 cohort B seed 8102 outside design seeds 8090-8099 PASS

[4] Repeatability
  C17 same seed reproduces exactly, a new seed differs     re-run identical; new seed moves readings 3.34 mmHg max PASS

[5] Edge cases and conditions (each: detectable condition + status flag)
  C18 moderate motion (late cycle): reading kept, MOTION   shift vs clean run -0.9/+0.1/+2.0 mmHg (limit 6), 11% excluded PASS
METRIC motion_moderate_max_shift_mmhg 2.04198
  C19 severe motion: no reading, MOTION flagged            45% excluded (blank above 35%), no reading   PASS
  C20 arrhythmia: flagged, reading within 8 mmHg of the regular run irregularity 0.33 (limit 0.15), shift vs regular rhythm -1.6/+1.3/+4.1 mmHg (limit 8) PASS
METRIC arrhythmia_index 0.333333
METRIC arrhythmia_max_shift_mmhg 4.11576
  C21 weak pulse (0.2x volume): no reading, WEAK_PULSE     MOA 0.18 mmHg (limit 0.35), no reading shown PASS
METRIC weak_pulse_moa_mmhg 0.176988
  C22 cuff leak: LEAK flagged, no reading                  aborted at 22.5 s (healthy cycle 63 s)       PASS
  C23 hypertensive 185/110: re-inflate, then reading       2 inflations, err -9.6/-2.2/+10.2 mmHg (MAP limit 8, SBP/DBP 12: wide PP) PASS
METRIC hypertensive_map_err_mmhg 2.16431
METRIC hypertensive_sbp_dbp_max_err_mmhg 10.1762
  C24 hypotensive 74/42: reading + HYPOTENSION flag        MAP 59.1 (< 60); worst err 6.4 mmHg          PASS
  C25 kinked hose: KINKED_HOSE, aborted before the cycle limit aborted at 31.9 s < 120 s, no reading        PASS
  C26 pump runaway: OVERPRESSURE stop at the limit         max cuff 299.9 mmHg (limit 300), cycle 24.1 s PASS
METRIC overpressure_max_mmhg 299.922
  C27 invalid configurations and subjects rejected         15/15 raised ValueError                      PASS

27/27 checks passed
figures written to docs/img/
exit code 0
```

How to read it:
- C01-C09 are physics and signal-chain cross-checks, each against something computed a different way: the cuff obeys dP = dV / C_total(P) to 1.2e-14 relative, the servo holds the commanded bleed in every 4-s chunk, and a constructed envelope with known crossings is recovered to 0.18 mmHg.
- C10-C16 are the accuracy study in the shape of ISO 81060-2: fit on cohort A, evaluate mean and SD on held-out cohort B, per reference-pressure band and per pressure. The t-tests ask whether any mean error differs from zero; none does at the Bonferroni-corrected level (worst p 0.021 against the 0.0167 threshold for 3 pressures, 0.0056 for the 9-band family). C16 confirms the reported seeds were never used to choose thresholds.
- C17-C27 are behaviour checks: same-seed reproducibility, then every detectable condition. Each edge case ends in a status flag; the four unsafe ones (leak, kinked hose, overpressure, timeout) end in an abort with no reading shown - leak, kinked hose and overpressure here, the timeout abort in the pytest suite (`test_cycle_time_limit_aborts`).
- C23's SBP/DBP error limit is 12 mmHg, wider than the study's 5 mmHg, and says so in its own output line: the 185/110 subject's 75 mmHg pulse pressure is the fixed-ratio method's known weak spot, so holding this one subject to the cohort-level band would be theatre. MAP, which comes from the peak rather than a ratio, is still held to 8 mmHg.

### Unit and regression tests (pytest)

`python3 -m pytest -v` (docs/pytest.log).

```
$ python3 -m pytest -v   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/08-nibp-oscillometric
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 70 items

tests/test_analyze.py ...............                                    [ 21%]
tests/test_cuff.py ............                                          [ 38%]
tests/test_filters.py ........                                           [ 50%]
tests/test_metrics.py ....                                               [ 55%]
tests/test_monitor.py ...................                                [ 82%]
tests/test_physiology.py ............                                    [100%]

=============================== warnings summary ===============================
tests/test_metrics.py::test_bias_sd_rms_hand_computed_with_nan_excluded
  /Library/Frameworks/Python.framework/Versions/3.13/lib/python3.13/site-packages/numpy/_core/fromnumeric.py:3860: RuntimeWarning: Mean of empty slice.
    return _methods._mean(a, axis=axis, dtype=dtype,

tests/test_metrics.py::test_bias_sd_rms_hand_computed_with_nan_excluded
  /Library/Frameworks/Python.framework/Versions/3.13/lib/python3.13/site-packages/numpy/_core/_methods.py:145: RuntimeWarning: invalid value encountered in scalar divide
    ret = ret.dtype.type(ret / rcount)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 70 passed, 2 warnings in 6.01s ========================
exit code 0
```

The tests hand-check the cuff equations (compliance, dP = dV/C, creep, relief valve), the filter responses, ramp rejection and the Hilbert envelope on known tones, MOA and ratio crossings on constructed envelopes, the ratio fit recovering the ratios of a known envelope model, the servo's equation (18) and its anti-windup clamp, and every monitor path - healthy cycle, re-inflation, and each abort/flag - on full simulated cycles. The two RuntimeWarnings are raised on purpose by the degenerate-input test, which asserts the statistics return NaN instead of crashing on an empty error array.

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). Each mutant breaks one safeguard and runs the full check list; it is caught when at least one check fails.

```
$ python3 tools/negative_gate.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
NIBP oscillometric analyzer 08 - negative gate (each mutant breaks one safeguard)
baseline: all checks pass
  M1   motion-artefact mask never fires                 caught      failing: C18, C19
  M2   insufficient-occlusion / re-inflate removed      caught      failing: C10, C13, C14, C15, C23
  M3   software overpressure stop at 350 not 300        caught      failing: C26
  M4   leak (fast deflation) abort limit removed        caught      failing: C22
  M5   weak-pulse floor removed (reading always shown)  caught      failing: C21
  M6   SBP/DBP ratio levels swapped at the MOA peak     caught      failing: C11, C13, C14, C15, C23
  M7   ratio fit returns textbook 0.55/0.85             caught      failing: C10, C13, C14, C15

7/7 mutants caught
exit code 0
```

All 7 mutants are caught, each by patching one safeguard: the motion-artefact mask (M1), the insufficient-occlusion detection that triggers re-inflation (M2), the software overpressure stop, raised from 300 to 350 mmHg so only the mechanical relief at 330 would catch a runaway (M3), the fast-deflation leak abort (M4), the weak-pulse floor (M5), the characteristic-ratio application on the wrong side of the MOA peak (M6) and the ratio fit itself, replaced by the textbook constants (M7). A crash is reported separately and not counted as caught; no mutant crashed. M2 and M6 also fail accuracy checks beyond their own edge case, honestly: re-inflation protects the high-SBP subjects and the ratios set every reading, so removing either degrades the cohort results too.

### Figures

Raw cuff trace with inflate/hold/deflate shading, and a zoom on the heartbeat oscillations with their extracted envelope:

[Open the full-size figure](docs/img/cuff_trace.png)

The MOA method on one held-out subject: pressure-binned envelope, the fitted ratio levels and the readings against the subject's true pressures:

![MOA method](docs/img/moa_method.png)

Tuning-cohort envelopes with the fitted characteristic ratios:

![Ratio fit](docs/img/ratios_fit.png)

Held-out cohort B, reading minus truth for SBP/MAP/DBP with mean +/- 1.96 SD lines and the ISO-shaped band:

![Cohort validation](docs/img/cohort_validation.png)

Six of the edge conditions with their abort/re-inflate events marked:

![Edge cases](docs/img/edge_cases.png)

## Standards

- **ISO 81060-2:2013** (clinical validation of automated sphygmomanometer measurement): this project follows the *shape* of its accuracy study - at least 85 subjects, mean error within 5 mmHg and SD within 8 mmHg per pressure, and a validation set independent of the fitting set - on synthetic subjects only. Real validation measures people against a reference device; nothing here is a compliance claim, and the numbers describe this model on its own population model.
- **IEC 80601-2-30** (autonomous non-invasive blood pressure monitors): the safety shapes followed as a design exercise are the overpressure limit, the maximum cycle time, and the pattern of detectable conditions with an indication (here status flags) and no reading shown when the measurement cannot support one. No compliance claim.
- **The oscillometric method** (maximum-oscillation-amplitude with characteristic ratios, the classic fixed values being near 0.55 / 0.85): implemented as equations (14)-(17), with the ratios treated as fit parameters, which is also how the literature treats them - they are device- and population-dependent, not constants of nature.

## Design notes

- Every equation sits next to its code: cuff compliance (8), dP/dt (9), tissue creep (10) and the sensor model in `nibp_sim/cuff.py`; the baseline, band-pass, Hilbert envelope and motion mask (11)-(14) in `filters.py`; pressure binning, MOA, ratio crossings and the condition logic (14)-(17) in `analyze.py`; the servo bleed controller (18) and the cycle state machine in `monitor.py`; the arterial waveform and compliance model (1)-(7) in `physiology.py`.
- The 1 s median baseline was chosen over a linear high-pass because the median of a ramp is its centre value: the inflate/deflate corners do not ring, and a bare ramp produces exactly zero AC (the tests check both). The cost is that the median window interacts with the oscillation period, so the chain's absolute gain on a synthetic tone is not unity - the ratios are therefore calibrated in the pressure domain on the tuning cohort, not assumed.
- The ratios this fit finds (0.36 / 0.67) are far from the textbook 0.55 / 0.85 because the synthetic envelopes differ in shape from real cuffs (the small-vessel recruitment term keeps the low-pressure tail fat). The direction of the asymmetry (the low side needs the larger ratio) matches, and the honest conclusion is the same one device makers give: ratios are fitted, not universal.
- Overpressure protection is layered on purpose: a software comparator at 300 mmHg drives the pump power relay and the exhaust solenoid; a purely mechanical relief at 330 mmHg works with every software path dead; the negative gate raises the software limit to prove the second layer exists but is not what the checks rely on.
- The motion mask closes over 1 s gaps and dilates by 3 s: a burst's interior dips below the thresholds at every zero crossing of its tones, and the dilation also covers the envelope low-pass spread. The occlusion (re-inflate) check is skipped when the early deflation window is itself mostly masked, so artefact cannot fake "not occluded".

## Known limitations

- Synthetic only. The arterial-compliance shape, pulse volumes, tissue-offset spread (+/- 6 mmHg, chosen so the study has error to detect) and noise levels are assumptions; no skin or arm-tissue mechanics beyond the compliance offset, no cuff wrap dynamics, no hydrostatic (arm-position) correction.
- The accuracy numbers describe this model measured against its own truth. They say nothing about any real device, and a real study's reference-device error (auscultation or intra-arterial) is not represented.
- One re-inflation, capped at 280 mmHg: a subject above that systolic pressure would never be occluded and gets no reading; extreme hypertension beyond the tested edge case is not handled.
- The arrhythmia logic is a beat-interval irregularity heuristic calibrated on an ectopy-every-third-beat pattern; atrial fibrillation with chaotic beat-to-beat amplitude is not modelled.
- The held-out study still shares the same forward model for all subjects (the same equations with different parameters). Model error shared by cohort A and cohort B is invisible to the study by construction; only parameter variation is tested.

## Status

Done:
- The complete engine: cuff pneumatics, synthetic physiology, signal chain, MOA reading with fitted ratios, and the monitor state machine with safety stops, re-inflation and status flags.
- Validation script (27 checks, figures), 70 unit and regression tests, a 7-mutant negative gate, and documentation whose numbers all come from the logs in docs/.

Not done:
- Real clinical or reference-device data, hardware of any kind, the full IEC 80601-2-30 requirement set, auscultatory reference modelling, arm-position and hydrostatic effects.

## Tools used

- Python 3.13.2 with numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
- pytest 9.0.2

## Credits

Designed, specified and verified by Shon Zinger. Claude (Anthropic) assisted with: the cuff and physiology models, the signal chain and monitor, the validation script, the tests and negative gate, and documentation.
