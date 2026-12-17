# 09 - EMG muscle-fatigue monitor (synthetic contractions)

## In plain words

**What changes in a muscle signal when someone sustains the same effort?**

1. A simulated muscle recruits motor units to maintain force while fatigue slows the electrical impulses traveling along the fibers.
2. Virtual electrodes record the combined activity. The processor splits the recording into windows and finds the frequency that divides signal power in half.
3. A falling median frequency can reveal the modeled fatigue even while force stays nearly constant. Comparing both traces helps separate effort from fatigue.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#09)**

[![EMG muscle fatigue · Mean and Median · Time (s)](../docs/motion/09.gif)](https://shonzinger-spec.github.io/ee-portfolio/#09)

## Simulation output

![Dose response](docs/img/dose_response.png)

![Cohort validation](docs/img/cohort_validation.png)

![Edge cases](docs/img/edge_cases.png)

![Spectral tracking](docs/img/spectral_tracking.png)

## Design and test details

- **What it is:** a program that simulates surface-EMG recordings of a muscle holding a constant-force contraction, plus the signal processing that turns the downward drift of the signal's frequency content into a muscle-fatigue index.
- **Why it matters:** during a sustained contraction, muscle-fibre conduction velocity falls, and the EMG spectrum shifts down with it. Tracking that shift (mean frequency MNF, median frequency MDF) is the standard non-invasive fatigue marker in rehab, ergonomics and sports science.
- **What was done:** I built the whole chain in Python - a motor-unit pool with size-ordered recruitment and fatigue-slowed conduction velocity, a force servo, a 6-channel linear electrode array, the filter/STFT chain, a robust trend estimator, and a verdict layer with quality gates. It is tested like a validation engineer would: a 37-check scripted validation, 106 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** on 20 held-out synthetic subjects, the calibrated fatigue index reads the planted fatigue rate to -0.0342 mean relative error (SD 0.0648), the measured index rises monotonically with contraction intensity (Spearman rho 0.972), and every fault condition - mains interference, taps, ECG crosstalk, detached electrodes, low SNR, exhaustion - ends in a status flag or a withheld verdict, never in a silently wrong number.
- **Try it:** `python3 main.py`

A Python engine for a sustained isometric contraction experiment on synthetic subjects. The physiology layer builds a pool of 40 active motor units with onion-shell firing rates, size-ordered conduction velocities that fall with a planted dose-response fatigue law, MUAP propagation along a 6-channel 10-mm array, and a force servo that holds the target %MVC until the drive collapses at exhaustion. The signal chain high-passes, notches the mains, STFTs the interfered array, and estimates per-channel MNF/MDF; a Theil-Sen trend turns the spectral drift into a fatigue index, and an array-consensus step requires most channels to agree before any verdict. The index is linearly calibrated on one synthetic cohort and evaluated on a held-out second cohort. The verdict layer treats every reading as guilty until the quality gates support it: mains and ECG-crosstalk detectors, an artefact mask, detachment and dropout checks, an SNR gate and an agreement gate, each able to flag or withhold the reading.

Everything is simulation. The subjects, the motor-unit pool and every threshold are assumptions made for this project so the example has something to show; no hardware was built, no human data was recorded, and nothing here is a clinical, regulatory or compliance claim about any real device.

| Item | Value |
|---|---|
| Recording model | 6 channels (IED 10 mm linear array around the innervation zone), 1000 Hz, 36 s contractions, ADC step 0.15 uV, rails +/- 5 mV, sensor noise 2 uV sd |
| Motor-unit pool | 40 active + 12 background units, conduction velocity 3.0-5.6 m/s (size-ordered), firing 8-32 Hz onion-shell, dose-response fatigue lambda = 0.0031 /s at 40 %MVC x (%MVC/40)^1.5, conduction velocity floor 0.5 x v0 |
| Signal chain | 20 Hz high-pass, notches at 50/60/100/120 Hz (Q 30), 450 Hz low-pass (all zero-phase SOS); STFT Hann 0.512 s / 50 % overlap / nfft 2048, band 20-400 Hz; MNF = spectral first moment, MDF = spectral median |
| Fatigue index | Theil-Sen slope of MNF vs time, array consensus = median channel index, linear calibration (slope 0.8801, intercept +0.000161 /s fitted on cohort A) |
| Quality gates | detach: sub-Hz drift pp > 2500 uV or RMS > 8x array median; dropout: RMS < 4 uV; artefact window > 50 % masked, flag at 2 %, withhold at 30 %; SNR flag < 22 dB, withhold < 12 dB; agreement >= 60 % of channels within 35 % of the median |
| Calibration study | 20 synthetic subjects per cohort; fitted on cohort A (seed 8101), validated on held-out cohort B (seed 8102); limits \|mean rel err\| <= 0.08, SD <= 0.20, worst of 3 dose bands <= 0.15 |
| Simulated results | held-out cohort B (20/20 verdicts): mean -0.0342, SD 0.0648 relative error; dose bands worst \|mean\| 0.0488 (limit 0.15); dose-response Spearman rho 0.972 (median index 0.00084 -> 0.01059 /s at 20 -> 80 %MVC); planted CV drop vs MNF slope rho 0.976; test-retest CV 6.9 % over 10 seeds |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 37 checks, metrics, figures in docs/img/  (~100 s)
python3 -m pytest                # unit and regression tests  (~7 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~15-30 min)
```

The library on its own:

```python
from emg_fatigue import AnalysisConfig, SimConfig
from emg_fatigue.analyze import analyze_fatigue
# see main.py's configuration header for the full parameter set and seeds
```

## Engineering why

The estimator trusts medians over means at every level - Theil-Sen trends instead of least squares, median-across-channels consensus instead of averaging - because a single tap or a 50 Hz beat corrupts a mean but not a median, and the validation shows the difference (2 corrupted windows out of 20 move a least-squares slope by 19 % and the Theil-Sen slope by 0 %). The verdict layer withholds rather than guesses: nine distinct fault conditions end in a named flag, and five of them (severe motion, low SNR, exhaustion, too-short recordings, disagreeing channels) withhold the index entirely, because a fatigue number without a quality statement is how rehab programs get lied to. The cost of that honesty is specificity - every gate threshold is a tuning choice made on design seeds and disclosed in the configuration header, and the held-out cohort is what keeps that tuning honest.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-12 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
EMG muscle-fatigue monitor 09 - main.py (synthetic contractions; simulation only, no hardware, no human data, no compliance claim)
Configuration
  recording: 6 channels (IED 10 mm linear array around the innervation zone), 1000 Hz, 36 s contractions, ADC step 0.15 uV, rails +/- 5 mV, input noise 2 uV sd
  pool: 40 active + 12 background motor units, conduction velocity 3.0-5.6 m/s (size-ordered), firing 8-32 Hz onion-shell, dose-response lambda = 0.0031 /s at 40 %MVC x (%MVC/40)^1.5
  signal chain: 20 Hz high-pass, notches at 50/60/100/120 Hz (Q 30), 450 Hz low-pass (all zero-phase SOS); STFT Hann 0.512 s / 50% overlap / nfft 2048, band 20-400 Hz; Theil-Sen trends; array consensus = median channel index
  gates: detach if sub-Hz drift pp > 2500 uV or RMS > 8x array median; dropout if RMS < 4 uV; artefact window > 50% masked, flag at 2%, withhold at 30%; SNR flag < 22 dB, withhold < 12 dB; agreement >= 60% of channels within 35% of the median
  cohorts: 20 synthetic subjects each; linear calibration (eq. 32) fitted on cohort A (seed 8101), validated on held-out cohort B (seed 8102); limits: |mean rel err| <= 0.08, SD <= 0.2, worst of 3 dose bands <= 0.15
  seeds: thresholds and limits chosen on design seeds 8090-8099; cohort A 8101, cohort B 8102, edge cases 8203, repeats 8104, model checks 8105, dose 8106, multiplier sweep 8300 - reported results use no design seed

[1] Physiology and signal model
  P01 MUAP kernel: spectrum and time scale with conduction velocity MNF ratio at 0.8 v0: 0.808, 0.811, 0.809 (0.800 +/- 0.03); peak lag 4 -> 6 samples (1.25x +/- 1.5) PASS
METRIC kernel_mnf_ratio_worst 0.0108716
  P02 STFT moments of 80 Hz + 0.5x(160 Hz) tones           MNF 96.00 Hz (96.00), MDF 80.13 Hz (80.00), worst window error 0.13 Hz PASS
METRIC two_tone_moment_err_hz 0.128937
  P03 onion-shell firing law: hand-computed rates, saturation clip worst rate error at D = 0.5: 0.0e+00 Hz (hand equation 4); max rate at D = 1.05: 32.00 Hz (R_MAX 32) PASS
METRIC firing_law_err_hz 0
  P04 conduction-velocity model v = v0 (1 - fatigue), 50% floor worst model error 0.0e+00 m/s at fatigue 0.3; at the fatigue cap the floor is 0.500 x v0 (0.500) PASS
  P05 force servo: bisection targets, hold, exhaustion sag target errors 2.2e-16 (limit 1e-3); held force 0.599 (target 0.600 +/- 0.03); exhausted force 0.079 < 0.510 after the drive cap collapses PASS
METRIC servo_hold_err 0.000798555
  P06 planted truth: pool CV drop matches the dose law over the contraction pool CV 4.02 -> 3.35 m/s (16.7% drop vs 17.1% planted mean dose, size-boost weighting) PASS
METRIC planted_cv_drop_frac 0.167084
  P07 same seed reproduces the recording exactly, a new seed differs bit-identical re-run; new seed re-rolls spikes and noise PASS

[2] Signal chain
  S01 filter chain: flat band, mains and band edges rejected 150/200/300 Hz -0.03/-0.01/-0.00 dB; 10 Hz -24.1, 50 Hz -240, 60 Hz -240, 490 Hz -56.2 dB PASS
METRIC chain_150hz_db -0.0303781
METRIC chain_10hz_db -24.134
METRIC chain_490hz_db -56.1936
  S02 mains detector: clean quiet, 50 and 60 Hz flagged    line ratio clean 1.14 (< 6), +50 Hz 2344, +60 Hz 2309 (> 100) PASS
METRIC line_ratio_clean 1.13917
METRIC line_ratio_50hz 2343.8
  S03 notches remove the mains tone from the analysis chain RMS with 300 uV 50 Hz after notching 49.79 uV vs clean 49.12 uV (+1.3%, limit 5%) PASS
METRIC notch_residual_frac 0.0134586
  S04 artefact mask covers a tap burst, quiet EMG stays clean masked share in the burst core 100% (>= 95%), dilation past the burst True, quiet stretch 0.00%, clean EMG 0.00% (<= 1%) PASS
METRIC mask_burst_share 1
  S05 ECG-crosstalk detector: cardiac train found, EMG and stochastic taps not ECG on EMG True, plain EMG False, 1 Hz regular taps True, irregular taps False PASS
  S06 SNR estimator falls monotonically as sensor noise grows noise x1 34.0 dB, x4 27.0 dB, x16 15.7 dB (drop 18.3 dB) PASS
  S07 STFT grid and window RMS hand-computed               10 windows for 3 s (times 0.256..2.560 s); RMS(const 3) 3.0, RMS(2 uV sine) 1.414 (2/sqrt(2) = 1.414) PASS
  S08 trend estimator survives 2 corrupted windows out of 20 Theil-Sen slope -0.6200 vs clean -0.6200 Hz/s (0.0%, limit 2%); least squares would give -0.7375 (18.9%) PASS
METRIC ts_robust_err_frac 7.16273e-16

[3] Fatigue estimation on simulated contractions
  F01 healthy contraction: index recovers the planted fatigue rate planted 0.00450 /s, measured 0.00492 /s (+9.4%, limit 40%); MNF slope -0.760, MDF -0.767 Hz/s; status OK PASS
METRIC fi_single_rel_err 0.0938391
METRIC fi_single_mnf0_hz 149.793
  F02 dose-response: measured index rises monotonically with %MVC median index 0.00084, 0.00218, 0.00670, 0.01059 /s at 20/40/60/80 %MVC; Spearman rho 0.972 (limit 0.9) PASS
METRIC dose_rho 0.971625
METRIC dose_median_fi_20mvc 0.00083697
METRIC dose_median_fi_40mvc 0.00218086
METRIC dose_median_fi_60mvc 0.00669615
METRIC dose_median_fi_80mvc 0.0105889
  F03 planted CV drop vs measured MNF slope move together  CV drop 0.063, 0.110, 0.150, 0.230 vs MNF slope -0.235, -0.425, -0.624, -0.972 Hz/s at x0.4/0.7/1/1.5; rho(CV) 0.976, rho(slope) -0.976 PASS
METRIC mult_rho_cvdrop 0.9759
METRIC mult_rho_mnfslope -0.9759
  F04 calibration fit describes its own cohort (A)         19/20 verdicts; slope 0.8801, intercept +0.000161 /s; worst |rel err| 13.5% PASS
METRIC cal_slope 0.880123
METRIC cal_intercept_per_s 0.000160932
  F05 held-out cohort B: |mean| <= 0.08, SD <= 0.20 relative error 20/20 verdicts; mean -0.0342, SD 0.0648 relative PASS
  F06 no dose band biased beyond 0.15 relative (3 bands)   worst band |mean| 0.0488 (limit 0.15); min p 0.029 vs Bonferroni alpha 0.0125 (0.05/4) PASS
METRIC cohortB_mean_rel_err -0.0342285
METRIC cohortB_sd_rel_err 0.0648015
METRIC cohortB_t_pvalue 0.028991
METRIC cohortB_band_0.0018_0.0023_mean -0.0487731
METRIC cohortB_band_0.0024_0.0046_mean -0.0435948
METRIC cohortB_band_0.0047_0.0097_mean -0.0123955
      info: raw (uncalibrated) index on cohort B: mean +0.0393 relative - the calibration removes the estimator's systematic over-read
  F07 amplitude marker: RMS rises with fatigue on cohort B ln(RMS) slope median +0.00193 /s, positive for 100% of 20 verdicts (MUAPs broaden as CV falls) PASS
METRIC cohortB_rms_slope_median 0.00192661
  F08 test-retest over 10 seeds: CV of the index           index 0.00452 +/- 0.00031 /s (CV 6.9%, limit 10%), same fixed subject pool PASS
METRIC retest_cv 0.0689541
  F09 reported seeds never used for tuning                 all report seeds outside the design block 8090-8099 PASS

[4] Edge cases and conditions (each: detectable condition + status flag)
  E01 mains 50 Hz: POWERLINE flag, reading kept            status POWERLINE; index shift vs clean run -9.1% (limit 20%) - the notches protect the estimate PASS
METRIC edge_powerline_50_rel -0.0914302
  E02 mains 60 Hz: POWERLINE flag, reading kept            status POWERLINE; index shift vs clean run -2.6% (limit 20%) - the notches protect the estimate PASS
METRIC edge_powerline_60_rel -0.0264279
  E03 moderate motion (2 taps): ARTEFACT flag, reading kept status ARTEFACT; 5.1% of samples masked; index shift +4.7% (limit 20%) PASS
METRIC edge_motion_moderate_rel 0.0474706
  E04 severe motion (14 taps): reading withheld, ARTEFACT flag status ARTEFACT; 32.0% masked (withhold above 30%), no reading shown PASS
  E05 ECG crosstalk (2 mV QRS): flagged, reading kept      status ECG_CROSSTALK; index shift -9.5% (limit 20%); QRS trains do not mask as motion PASS
METRIC edge_ecg_rel -0.0952297
  E06 one detached electrode: DETACHMENT flag, channel excluded status DETACHMENT; 5/6 channels usable; index shift +8.0% (limit 20%) PASS
METRIC edge_detach_rel 0.0800163
  E07 two dropped-out electrodes: DROPOUT flag, reading kept status CHANNEL_DROPOUT; 4/6 usable; index shift +0.8% (limit 25%) PASS
METRIC edge_dropout_rel 0.00810497
  E08 8x sensor noise: LOW_SNR flag, reading kept          status LOW_SNR; SNR 20.9 dB (flag < 22); index shift +4.7% PASS
METRIC edge_lowsnr_flag_rel 0.0469816
  E09 35x sensor noise: LOW_SNR, reading withheld          status LOW_SNR; SNR 9.8 dB (withhold < 12), no reading shown PASS
  E10 task exhaustion at 20 s: TASK_EXHAUSTED, reading withheld status TASK_EXHAUSTED; force sags below 85% of target, no reading shown PASS
  E11 6 s recording (minimum 8 s): TOO_SHORT, reading withheld status TOO_SHORT; no spectral trend is estimable, no reading shown PASS
  E12 channels disagree (half-fatigued array): LOW_AGREEMENT, withheld status LOW_AGREEMENT; agreement 0% (require >= 60%), no reading shown PASS

[5] Configuration validation
  V01 invalid configurations and parameters rejected       28/28 raised ValueError                      PASS

37/37 checks passed
figures written to docs/img/
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (docs/pytest.log). 106 tests; the one warning is an intentional
constant-input case for the Spearman helper.

```
$ python3 -m pytest -v   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/09-emg-fatigue
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 106 items

tests/test_analyze.py .....................                              [ 19%]
tests/test_filters.py ...........                                        [ 30%]
tests/test_metrics.py ..............                                     [ 43%]
tests/test_physiology.py ..................                              [ 60%]
tests/test_spectral.py ...................                               [ 78%]
tests/test_synth.py .......................                              [100%]

============================== warnings summary ===============================
tests/test_metrics.py::test_spearman_rho_monotone_cases
  /Users/shonzinger/Career/ee-portfolio-projects/09-emg-fatigue/emg_fatigue/metrics.py:78: ConstantInputWarning: An input array is constant; the correlation coefficient is not defined.
    result = stats.spearmanr(x[keep], y[keep])

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 106 passed, 1 warning in 6.36s ========================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). 8 mutants, one per safeguard; a crash
is reported separately and does not count as caught.

```
$ python3 tools/negative_gate.py   # 2026-12-12, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8

EMG muscle-fatigue monitor 09 - negative gate (each mutant breaks one safeguard)
baseline: all checks pass
  M1   mains notches removed from the chain             caught      failing: E01, E02
  M2   artefact mask never fires                        caught      failing: E03, E04
  M3   channel-quality gate disarmed                    caught      failing: E06, E07
  M4   slope estimator is least squares, not Theil-Sen  caught      failing: S08, E05
  M5   MNF/MDF tracker halves the drift                 caught      failing: F01
  M6   inter-channel agreement check removed            caught      failing: E12
  M7   SNR gate removed (reading always shown)          caught      failing: E08, E09
  M8   calibration sign flipped                         caught      failing: F04, F05, F06

8/8 mutants caught
exit code 0
```

## Standards (shape only)

IEC 60601 general-system thinking and SENIAM-style recording conventions (sensor placement,
inter-electrode distance, sampling well above the 450 Hz analysis band) shape the recording
model; the MNF/MDF downward-drift fatigue marker follows the established sustained-contraction
literature convention. This project does not claim compliance with any standard, and no clinical
or diagnostic performance is claimed for any real device or person.

## Design notes and limitations

- The conduction-velocity drop is the only fatigue mechanism modelled; real fatigue also changes
  firing rates, MUAP shapes and amplitude in ways this model simplifies.
- The synthetic array is a linear 6-electrode IED-10 mm layout; real high-density grids have
  different crosstalk and cancellation geometry.
- Gate thresholds (withhold at 30 % artefact masking, 12 dB SNR floor, 60 % agreement) are
  disclosed tuning choices made on design seeds 8090-8099 and validated only on this model.
- Theil-Sen over the ~140 windows of a 36 s contraction is O(n^2) in windows; longer recordings
  would need the median-of-slopes subsampling variant.

## Credits

Author: Shon Zinger. AI assistance: Claude (Anthropic) built the package, the validation script,
the tests and the negative gate; the lead session verified every number in this README against
the docs/*.log evidence and ran a fresh-context review before release. Everything is simulated;
"(simulated, open source)" applies throughout.
