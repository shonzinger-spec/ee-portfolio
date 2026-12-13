"""Validation script for the EEG alpha-wave neurofeedback engine (simulation only; no
hardware, no human data).

Simulates 10-electrode (10-20 subset) EEG sessions whose alpha rhythm follows the
Berger effect - rising with eyes-closed relaxation, suppressed by eyes-open task -
over a 1/f background, with blink/EOG artefacts and hardware faults. Runs the causal
real-time chain (mains notches, order-8 Butterworth 8-12 Hz band-pass, rolling RMS
envelope, quality gates, dwell + hysteresis alert state machine) against a threshold
calibrated on one synthetic cohort and evaluated on a held-out one. Then checks the
physiology, the filter network, the quality gates, the cohort study and every
detectable condition. Prints one PASS/FAIL line per check plus METRIC lines and saves
the figures to docs/img/. Exit code 0 means every check passed.

    python3 main.py            # full run with figures
    python3 main.py --no-plot  # checks only

The alpha rhythm follows the IFCN band convention and the 10-20 electrode system as
DESIGN SHAPE only, on synthetic subjects: the numbers describe this model, not any
device, and are not a compliance or clinical claim.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from eeg_alpha import (
    ALPHA_BAND_HZ, AMP_MAX_STD_UV, BLINK_DETECT_UV, BLINK_MAX_FRAC, CHANNEL_LABELS,
    DRIFT_PP_UV, FLAT_STD_UV, FS_HZ, FULL_SCALE_UV, Faults, OPEN_BLOCK_S, POP_JUMP_UV,
    POP_HOLD_S, RELAX_BLOCK_S, State, Status, Subject, AlphaEngine,
    AlertStateMachine, RollingRms, RmsConfig, ThresholdCalibration, EngineConfig,
    alert_onset_lag_s, analyze_session, background_noise_uv, binom_p_below,
    blink_indicator, bonferroni_alpha, build_schedule, contamination_fraction,
    design_alpha_sos, design_drift_lp_sos, design_notch_sos, detection_rate,
    drifting_channels, drowsy_subject, false_alarm_rate, flat_channels,
    generate_session, group_delay_s, mains_line_ratio, out_of_range_channels,
    pop_isolated_jumps, pop_jump_uv, posterior_alpha_gains, rail_fractions,
    relax_blocks, response_db, rolloff_db_per_octave, sample_subject,
    steady_state_mask, validate_subject, withheld_fraction,
)
from scipy import signal as sp_signal

# ----------------------------------------------------------------------------------------
# Configuration: every constant and seed used by the checks
# ----------------------------------------------------------------------------------------
DURATION_SESSION_S = 60.0           # standard study session length
OPEN_BLOCK_S_CHECK = OPEN_BLOCK_S   # 12 s eyes-open blocks in the study schedule
RELAX_BLOCK_S_CHECK = RELAX_BLOCK_S  # 20 s eyes-closed blocks
N_COHORT = 12                       # sessions per cohort (calibration + held-out)
N_SWEEP_SHORT = 10                  # 30 s sessions in the length sweep
N_SWEEP_LONG = 10                   # 120 s sessions in the length sweep
SWEEP_LENGTHS_S = (30.0, 60.0, 120.0)
N_OPEN_ONLY = 2                     # eyes-open-only edge sessions

DET_LIMIT = 0.70                    # held-out detection rate limit (relax time alerted)
FA_LIMIT = 0.10                     # held-out false-alarm rate limit (open time alerted)
SWEEP_DET_LIMIT = 0.70              # detection limit at every session length
SWEEP_FA_LIMIT = 0.12               # false-alarm limit at every session length
SEP_RATIO_MIN = 1.8                 # steady relax/open envelope median ratio
ALERT_SWITCH_MAX = 16               # alert toggles per 60 s session (flicker)
ONSITE_SLACK_S = 0.4                # measured onset lag may exceed the budget by this
MAIN_DET_LIMIT = 0.65               # mains/dead-channel detection must stay near clean

# Seeds. 8500-8509 were used while choosing every threshold and limit below (subject
# population ranges, gate levels, dwell/hysteresis, the calibration floor/margin and
# these check limits); every reported result uses seeds that played no part in any
# choice. Cohort A 8511+i, cohort B 8550+i, length sweep 8565/8575+i, edge cases
# 8516+i, model and generator checks 8517+i, latency 8518, open-only 8536+i - none
# inside the forbidden design block and none shared between the calibration cohort
# and the reported cohorts/sweeps (a shared seed would re-run a calibration session
# as a "held-out" one).
SEED_DESIGN_START, SEED_DESIGN_STOP = 8500, 8510   # threshold-design seeds (tuning only)
SEED_COHORT_A = 8511                # calibration cohort (threshold fit)
SEED_COHORT_B = 8550                # held-out validation cohort (never used for tuning)
SEED_SWEEP_SHORT = 8565             # 30 s sessions of the length sweep
SEED_SWEEP_LONG = 8575              # 120 s sessions of the length sweep
SEED_EDGE = 8516                    # edge-case demonstrations
SEED_MODEL = 8517                   # physiology / generator spot checks
SEED_LATENCY = 8518                 # S05 latency measurement session

IMG_DIR = Path(__file__).resolve().parent / "docs" / "img"

ENGINE_CFG = EngineConfig()         # all gate levels live in the EngineConfig defaults

# Edge-case fault table: (name, fault kwargs, session kwargs)
EDGE_CASES = [
    ("blink_storm", dict(blink_rate_mult=6.0), {}),
    ("dead_channel", dict(dead_channels=(5,)), {}),
    ("mains_50", dict(line_freq_hz=50.0, line_amp_uv=250.0), {}),
    ("mains_60", dict(line_freq_hz=60.0, line_amp_uv=250.0), {}),
    ("electrode_pop", dict(pop_channels=(4,), pop_times_s=(25.0,), pop_amp_uv=1500.0),
     {}),
    ("saturation", dict(saturate_channels=(8,), saturate_from_s=30.0), {}),
    ("impedance_drift", dict(drift_channels=(6,), drift_amp_uv=800.0,
                             drift_start_s=30.0), {}),
    ("too_short", dict(), dict(duration_s=10.0)),
]


class Report:
    """One PASS/FAIL line per check, METRIC lines for the numbers, info for context."""

    def __init__(self):
        self.results: list[tuple[str, bool]] = []
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} {'PASS' if passed else 'FAIL'}")

    @staticmethod
    def info(text):
        print(f"      info: {text}")

    @staticmethod
    def metric(name, value):
        print(f"METRIC {name} {value:.6g}")


def print_configuration():
    cfg = ENGINE_CFG
    print("Configuration")
    print(f"  recording: {len(CHANNEL_LABELS)} electrodes ({', '.join(CHANNEL_LABELS)}; "
          f"10-20 subset, FP1/FP2 = EOG pair), {FS_HZ:g} Hz, {DURATION_SESSION_S:g} s "
          f"standard sessions, ADC step 0.1 uV, rails +/- {FULL_SCALE_UV / 1000.0:g} mV, "
          f"sensor noise 1.2-1.9 uV sd")
    print(f"  generator: delta/theta/alpha/beta oscillators (6 sinusoids per band, "
          f"common-source mix kappa 0.45 for alpha), 1/f background (3.8-5.2 uV rms), "
          f"Berger reactivity x4.0-5.5, occipital-dominant alpha, blinks 9-15/min x "
          f"120-260 uV at FP1/FP2")
    print(f"  real-time chain: causal notches 50/60 Hz (Q 30), order-8 Butterworth "
          f"8-12 Hz, rolling RMS {cfg.rms_window_s} s window / {cfg.block_s} s hop, "
          f"posterior-weighted fusion (O1/O2 dominant), settle {cfg.settle_s} s")
    print(f"  alert logic: dwell {cfg.engage_dwell_s} s engage / {cfg.release_dwell_s} s "
          f"release, hysteresis {cfg.hysteresis_frac:.2f} (thr_off = thr_on x "
          f"{cfg.threshold_off_factor:.2f}), drowsy gate theta/alpha > "
          f"{cfg.drowsy_ratio} for {cfg.drowsy_dwell_s} s")
    print(f"  quality gates: blink contamination > {cfg.blink_max_frac:.2f} over "
          f"{cfg.blink_gate_window_s} s withholds; flat < {FLAT_STD_UV} uV sd; rail "
          f"share > {cfg.rail_frac_max:.2f}; drift pp > {DRIFT_PP_UV} uV / "
          f"{cfg.drift_window_s} s; raw std > {cfg.amp_max_std_uv:g} uV; isolated pop "
          f"jump > {POP_JUMP_UV:g} uV/sample, hold {POP_HOLD_S} s; mains ratio > 6")
    print(f"  cohorts: {N_COHORT} sessions each; threshold = max Youden J on steady-"
          f"state cohort A hops (transitions excluded from the fit, guard 2.5 s; floor "
          f"= steady open p99.9 + 0.3 uV; steady FPR <= 0.02), evaluated on held-out "
          f"cohort B; limits detection >= {DET_LIMIT}, false alarm <= {FA_LIMIT}")
    print(f"  seeds: thresholds and limits chosen on design seeds "
          f"{SEED_DESIGN_START}-{SEED_DESIGN_STOP - 1}; cohort A {SEED_COHORT_A}, "
          f"cohort B {SEED_COHORT_B}, sweep {SEED_SWEEP_SHORT}/{SEED_SWEEP_LONG}, "
          f"edge cases {SEED_EDGE}, model checks {SEED_MODEL}, latency {SEED_LATENCY} "
          f"- reported results use no design seed")


def simulate(subject: Subject, duration_s: float, seed: int,
             faults: Faults | None = None, threshold_uv: float = 6.0, **kw):
    """One session + analysis; returns (Recording, SessionResult)."""
    recording = generate_session(subject, duration_s, seed, faults, **kw)
    return recording, analyze_session(recording, ENGINE_CFG, threshold_uv)


def band_amplitude_uv(x_uv: np.ndarray, fs_hz: float,
                      band_hz: tuple[float, float]) -> float:
    """Offline measurement of a band's amplitude via Welch integration (uV rms)."""
    freqs, psd = sp_signal.welch(x_uv, fs=fs_hz, nperseg=min(x_uv.size,
                                                             int(round(8.0 * fs_hz))))
    sel = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    power = float(np.trapezoid(psd[sel], freqs[sel]))
    return float(np.sqrt(max(power, 1e-12)))


def alpha_band_channels(recording):
    """Offline 8-12 Hz band signals per channel (measurement only; the engine's
    real-time path stays causal - this zero-phase pass exists for the checks)."""
    return sp_signal.sosfiltfilt(design_alpha_sos(recording.fs_hz),
                                 recording.data_uv, axis=0)


def run_checks(make_plots=True):
    rep = Report()
    cfg = ENGINE_CFG
    print("EEG alpha-neurofeedback engine 15 - main.py (synthetic sessions; simulation "
          "only, no hardware, no human data, no compliance claim)")
    print_configuration()
    figures = {}

    # ================================================================== 1 physiology and generator
    rep.section("Physiology and generator")
    rng_model = np.random.default_rng(SEED_MODEL)
    subject_m = sample_subject(rng_model)
    rec_open, _ = simulate(subject_m, 24.0, SEED_MODEL,
                           open_block_s=24.0, relax_block_s=1.0)
    rec_relax, _ = simulate(subject_m, 30.0, SEED_MODEL + 1,
                            open_block_s=1.0, relax_block_s=30.0, start_open=False)

    fs = FS_HZ
    # P01: band peaks in-band + 1/f background slope
    o1 = rec_relax.data_uv[:, CHANNEL_LABELS.index("O1")]
    f3 = rec_relax.data_uv[:, CHANNEL_LABELS.index("F3")]
    c3 = rec_relax.data_uv[:, CHANNEL_LABELS.index("C3")]
    freqs_w, psd_o1 = sp_signal.welch(o1, fs=fs, nperseg=int(8 * fs))
    freqs_w, psd_f3 = sp_signal.welch(f3, fs=fs, nperseg=int(8 * fs))
    freqs_w, psd_c3 = sp_signal.welch(c3, fs=fs, nperseg=int(8 * fs))
    cores = {"delta": (1.0, 3.6, psd_f3), "theta": (4.6, 7.4, psd_f3),
             "alpha": (8.6, 11.4, psd_o1), "beta": (15.0, 24.0, psd_c3)}
    peak_ok = True
    peak_detail = []
    for name, (lo, hi, psd) in cores.items():
        sel = (freqs_w >= lo) & (freqs_w <= hi)
        f_peak = float(freqs_w[sel][int(np.argmax(psd[sel]))])
        prominence = float(np.max(psd[sel]) / max(np.median(psd[sel]), 1e-12))
        peak_ok &= lo <= f_peak <= hi and prominence >= 2.0
        peak_detail.append(f"{name} {f_peak:.1f} Hz (x{prominence:.0f})")
    bg = background_noise_uv(np.random.default_rng(SEED_MODEL + 2), int(30 * fs), fs,
                             subject_m.background_rms_uv)
    freqs_b, psd_b = sp_signal.welch(bg, fs=fs, nperseg=int(8 * fs))
    fit_sel = (freqs_b >= 1.0) & (freqs_b <= 40.0)
    slope = float(np.polyfit(np.log(freqs_b[fit_sel]), np.log(psd_b[fit_sel]), 1)[0])
    rep.check("P01", "band peaks inside their cores; 1/f background slope -1",
              peak_ok and -1.35 <= slope <= -0.65,
              f"{'; '.join(peak_detail)}; background PSD slope {slope:.2f} "
              f"(1/f ideal -1.00)")
    rep.metric("bg_psd_slope", slope)

    # P02: Berger reactivity vs the model expectation
    a_open = band_amplitude_uv(rec_open.data_uv[:, 8], fs, ALPHA_BAND_HZ)
    a_relax = band_amplitude_uv(rec_relax.data_uv[:, 8], fs, ALPHA_BAND_HZ)
    bg_inband = subject_m.background_rms_uv * np.sqrt(
        np.log(ALPHA_BAND_HZ[1] / ALPHA_BAND_HZ[0]) / np.log(40.0 / 0.5))
    ratio_model = (np.sqrt((subject_m.reactivity_ratio * subject_m.alpha_rms_open_uv) ** 2
                           + bg_inband ** 2)
                   / np.sqrt(subject_m.alpha_rms_open_uv ** 2 + bg_inband ** 2))
    ratio_measured = a_relax / max(a_open, 1e-9)
    rep.check("P02", "Berger effect: alpha rises with eyes closed (O1)",
              abs(ratio_measured - ratio_model) <= 0.15 * ratio_model,
              f"eyes-closed/open amplitude ratio {ratio_measured:.2f} vs model "
              f"{ratio_model:.2f} (planted reactivity x{subject_m.reactivity_ratio:.1f}, "
              f"limit 15%)")
    rep.metric("berger_ratio_measured", ratio_measured)
    rep.metric("berger_ratio_model", float(ratio_model))

    # P03: posterior topography + inter-channel alpha correlation
    band_relax = alpha_band_channels(rec_relax)
    amps = {c: float(np.sqrt(np.mean(band_relax[:, CHANNEL_LABELS.index(c)] ** 2)))
            for c in ("O1", "P3", "C3", "F3")}
    grad_ok = amps["O1"] > amps["P3"] > amps["C3"] > amps["F3"]
    corr_ok = True
    corr_detail = []
    for c1, c2 in (("O1", "O2"), ("P3", "P4"), ("C3", "C4"), ("F3", "F4")):
        r = float(np.corrcoef(band_relax[:, CHANNEL_LABELS.index(c1)],
                              band_relax[:, CHANNEL_LABELS.index(c2)])[0, 1])
        corr_ok &= 0.1 <= r <= 0.85
        corr_detail.append(f"{c1}-{c2} {r:.2f}")
    r_fp_o = float(np.corrcoef(band_relax[:, 0], band_relax[:, 9])[0, 1])
    corr_ok &= abs(r_fp_o) <= 0.5
    rep.check("P03", "posterior alpha gradient and inter-channel correlation",
              grad_ok and corr_ok,
              f"O1 {amps['O1']:.1f} > P3 {amps['P3']:.1f} > C3 {amps['C3']:.1f} > "
              f"F3 {amps['F3']:.1f} uV; corr {', '.join(corr_detail)}, FP1-O2 "
              f"{r_fp_o:.2f} (common source kappa 0.45, diluted by the independent "
              f"background where the alpha gain is small)")
    rep.metric("fp_o_alpha_corr", r_fp_o)

    # P04: blink morphology at FP1 and its frontal spread
    fp1 = rec_open.data_uv[:, 0]
    f4 = rec_open.data_uv[:, 3]
    blink_depth = float(-fp1.min())
    f4_depth = float(-f4.min())
    i_min = int(np.argmin(fp1))                     # largest blink: contiguous width
    i0 = i_min
    while i0 > 0 and abs(fp1[i0 - 1]) > blink_depth / 2.0:
        i0 -= 1
    i1 = i_min
    while i1 < fp1.size - 1 and abs(fp1[i1 + 1]) > blink_depth / 2.0:
        i1 += 1
    width_s = (i1 - i0 + 1) / fs
    spread = f4_depth / max(blink_depth, 1e-9)
    rep.check("P04", "blink artefact: >100 uV at FP1, frontal spread, sub-second",
              100.0 <= blink_depth and 0.1 <= spread <= 0.6 and 0.1 <= width_s <= 0.6,
              f"FP1 depth {blink_depth:.0f} uV (>= 100), F4/FP1 {spread:.2f} "
              f"(model gain 0.28), largest-blink width {width_s:.2f} s")
    rep.metric("blink_amp_fp1_uv", blink_depth)

    # P05: reproducibility
    rec_a, _ = simulate(subject_m, 20.0, SEED_MODEL + 3)
    rec_b, _ = simulate(subject_m, 20.0, SEED_MODEL + 3)
    rec_c, _ = simulate(subject_m, 20.0, SEED_MODEL + 4)
    same = np.array_equal(rec_a.data_uv, rec_b.data_uv)
    differs = not np.array_equal(rec_a.data_uv, rec_c.data_uv)
    rep.check("P05", "same seed reproduces the recording bit-for-bit, new seed differs",
              same and differs, "bit-identical re-run; new seed re-rolls everything")

    # ================================================================== 2 filter network and real-time chain
    rep.section("Filter network and real-time chain")
    sos_alpha = design_alpha_sos(fs)
    probe = np.array([6.5, 7.0, 10.0, 12.0, 13.9, 15.0, 24.0])
    resp = {f: float(v) for f, v in zip(probe, response_db(sos_alpha, probe, fs))}
    roll_hi = rolloff_db_per_octave(sos_alpha, 12.0, 24.0, fs)
    tau_g = float(group_delay_s(sos_alpha, np.array([10.0]), fs)[0])
    rep.check("S01", "alpha band-pass: flat centre, theta/beta edges rejected",
              resp[10.0] >= -1.0 and resp[12.0] >= -4.0 and resp[6.5] <= -30.0
              and resp[13.9] <= -30.0 and roll_hi >= 18.0,
              f"10 Hz {resp[10.0]:+.1f} dB (corners -3 dB); 6.5 Hz {resp[6.5]:.0f}, "
              f"7 Hz {resp[7.0]:.0f}, 13.9 Hz {resp[13.9]:.0f}, 15 Hz {resp[15.0]:.0f} "
              f"dB; roll-off 12->24 Hz {roll_hi:.0f} dB/oct")
    rep.metric("bandpass_6p5_db", resp[6.5])
    rep.metric("bandpass_13p9_db", resp[13.9])
    rep.metric("bandpass_rolloff_db_oct", roll_hi)
    rep.metric("bandpass_group_delay_s", tau_g)

    # S02: causality - blockwise streaming equals batch, no pre-response
    rng_s2 = np.random.default_rng(SEED_MODEL + 5)
    x_stream = rng_s2.normal(0.0, 10.0, (3000, 10))
    y_batch = sp_signal.sosfilt(sos_alpha, x_stream, axis=0)
    zi = np.zeros((sos_alpha.shape[0], 2, 10))
    y_blocks = []
    for start in range(0, 3000, 32):
        y_b, zi = sp_signal.sosfilt(sos_alpha, x_stream[start:start + 32], axis=0, zi=zi)
        y_blocks.append(y_b)
    y_blocks = np.vstack(y_blocks)
    impulse = np.zeros(500)
    impulse[100] = 1.0
    y_imp = sp_signal.sosfilt(sos_alpha, impulse)
    rep.check("S02", "causal streaming equals batch; no output before the input",
              np.array_equal(y_batch, y_blocks)
              and float(np.max(np.abs(y_imp[:100]))) == 0.0,
              "blockwise sosfilt with carried state bit-identical to one batch call; "
              "impulse response starts exactly at the impulse (zero before)")

    # S03: mains notches + detector
    sos_notch = design_notch_sos(fs)
    resp_n = {f: float(v) for f, v in
              zip((10.0, 50.0, 60.0), response_db(sos_notch, np.array([10.0, 50.0, 60.0]),
                                                   fs))}
    r_clean = max(mains_line_ratio(rec_relax.data_uv[1000:2000, c], fs)
                  for c in range(2, 10))
    rec_50 = generate_session(subject_m, 20.0, SEED_MODEL + 6,
                              faults=Faults(line_freq_hz=50.0, line_amp_uv=200.0))
    rec_60 = generate_session(subject_m, 20.0, SEED_MODEL + 6,
                              faults=Faults(line_freq_hz=60.0, line_amp_uv=200.0))
    r_50 = max(mains_line_ratio(rec_50.data_uv[1000:2000, c], fs) for c in range(2, 10))
    r_60 = max(mains_line_ratio(rec_60.data_uv[1000:2000, c], fs) for c in range(2, 10))
    rep.check("S03", "mains: notches surgical, detector quiet clean / fires on 50+60",
              resp_n[50.0] <= -30.0 and resp_n[60.0] <= -30.0 and resp_n[10.0] >= -0.5
              and r_clean < 3.0 and r_50 > 100.0 and r_60 > 100.0,
              f"notch 50/60 Hz {resp_n[50.0]:.0f}/{resp_n[60.0]:.0f} dB (10 Hz "
              f"{resp_n[10.0]:+.2f}); ratio clean {r_clean:.2f} (< 3), +50 Hz "
              f"{r_50:.0f}, +60 Hz {r_60:.0f} (> 100)")
    rep.metric("mains_ratio_clean", r_clean)
    rep.metric("mains_ratio_50hz", r_50)

    # S04: rolling RMS hand-computed + window grid
    ring = RollingRms(1, 10)
    ring.push(np.full((10, 1), 3.0))
    rms_const = float(ring.value()[0])
    ring2 = RollingRms(1, 20)
    tt = np.arange(20) / 20.0
    ring2.push((2.0 * np.sin(2.0 * np.pi * 2.0 * tt))[:, None])
    rms_sine = float(ring2.value()[0])
    window_samples = int(round(cfg.rms_window_s * fs))
    rep.check("S04", "rolling RMS hand-computed, window = 125 samples at 250 Hz",
              abs(rms_const - 3.0) <= 1e-12
              and abs(rms_sine - 2.0 / np.sqrt(2.0)) <= 0.02 and window_samples == 125,
              f"RMS(const 3 uV) {rms_const:.3f}; RMS(2 uV sine) {rms_sine:.3f} "
              f"(2/sqrt(2) = {2.0 / np.sqrt(2.0):.3f}); window {window_samples} samples")
    rep.metric("rms_window_samples", window_samples)

    # S05: latency budget vs measured alert onset (fixed 4 uV probe threshold: the
    # latency of the machine, not of any calibration)
    rec_lat, res_lat = simulate(subject_m, 40.0, SEED_LATENCY,
                                open_block_s=10.0, relax_block_s=30.0,
                                threshold_uv=4.0)
    spans = relax_blocks(build_schedule(40.0, 10.0, 30.0, True))
    lags = alert_onset_lag_s(res_lat.alert, res_lat.scored, res_lat.hop_times_s, spans)
    budget = 3.0 * tau_g + cfg.rms_window_s + cfg.engage_dwell_s + cfg.block_s
    lag_meas = float(np.min(lags)) if lags else float("nan")
    rep.check("S05", "first alert obeys the latency budget (ringup+window+dwell)",
              bool(np.isfinite(lag_meas)) and tau_g - 0.15 <= lag_meas
              <= budget + ONSITE_SLACK_S,
              f"measured onset {lag_meas:.2f} s after relax start; budget 3 x tau_g "
              f"{tau_g:.2f} + window {cfg.rms_window_s} + dwell {cfg.engage_dwell_s} "
              f"+ hop {cfg.block_s} = {budget:.2f} s (+{ONSITE_SLACK_S} slack)")
    rep.metric("alert_onset_lag_s", lag_meas)
    rep.metric("latency_budget_s", budget)

    # S06: dwell + hysteresis state machine, hand-driven
    sm = AlertStateMachine(cfg.engage_dwell_s, cfg.release_dwell_s, cfg.block_s)
    thr_on, thr_off = 5.0, 5.0 * cfg.threshold_off_factor
    seq = [(3.0, True)] * 4 + [(6.0, True)] * 8 + [(thr_off + 0.2, True)] * 6 \
        + [(thr_off - 0.1, True)] * 1 + [(3.0, True)] * 2 + [(6.0, True)] * 3
    outs = [sm.update(e, thr_on, thr_off, s) for e, s in seq]
    no_blip = not any(outs[:4])                          # 0.5 s blip must not alert
    engage_at = outs[11] and not outs[10]                # engages on the 8th above hop
    hysteresis_hold = all(outs[12:18])                   # between off/on: stays ON
    one_below_stays = outs[18]                           # 1 hop below thr_off: stays ON
    two_below_releases = not outs[19] and not outs[20]   # 2 hops below: OFF
    sm2 = AlertStateMachine(cfg.engage_dwell_s, cfg.release_dwell_s, cfg.block_s)
    sm2.update(6.0, thr_on, thr_off, True)
    sm2.update(6.0, thr_on, thr_off, False)              # unscored hop resets and clears
    rep.check("S06", "state machine: dwell required, hysteresis holds, reset on gap",
              no_blip and engage_at and hysteresis_hold and one_below_stays
              and two_below_releases and not sm2.alert,
              f"0.5 s blip -> no alert; engage after {cfg.engage_dwell_s} s above "
              f"thr_on; between thr_off/thr_on stays ON; release after "
              f"{cfg.release_dwell_s} s below thr_off; unscored hop resets")

    # ================================================================== 3 quality gates
    rep.section("Quality gates")
    # Q01: blink contamination estimator
    blink_env = 150.0 * np.exp(-0.5 * ((np.arange(500) / 250.0 - 1.0) / 0.09) ** 2)
    ind_blink = blink_indicator(blink_env, BLINK_DETECT_UV)
    quiet_env = 10.0 * np.sin(2.0 * np.pi * 10.0 * np.arange(500) / 250.0)
    ind_quiet = blink_indicator(quiet_env, BLINK_DETECT_UV)
    mixed = np.zeros(500, dtype=bool)
    mixed[100:150] = True
    frac_hand = contamination_fraction(mixed)
    rep.check("Q01", "blink contamination estimator: fires on blinks, quiet stays 0",
              bool(ind_blink[230:270].all()) and not ind_quiet.any()
              and abs(frac_hand - 0.1) <= 1e-12,
              f"150 uV blink > {BLINK_DETECT_UV:g} uV threshold: detected; 10 uV alpha "
              f"tone: 0 blinks; hand fraction 50/500 = {frac_hand:.2f}")
    # Q02: channel state gates
    rng_q = np.random.default_rng(SEED_MODEL + 7)
    live = rng_q.normal(0.0, 12.0, (250, 8))
    ring_live = np.hstack([live, np.zeros((250, 1))])
    flat = flat_channels(ring_live, FLAT_STD_UV)
    rails = np.zeros((250, 2))
    rails[:, 0] = FULL_SCALE_UV
    rails[:, 1] = live[:, 0]
    rail = rail_fractions(rails, FULL_SCALE_UV)
    big = rng_q.normal(0.0, 500.0, (250, 1))
    rep.check("Q02", "channel gates: flat electrode, rail pinning, amplitude range",
              bool(flat[-1]) and not flat[:-1].any() and rail[0] == 1.0 and rail[1] == 0.0
              and bool(out_of_range_channels(big, AMP_MAX_STD_UV)[0]),
              f"dead channel (sd < {FLAT_STD_UV} uV) -> CHANNEL_OFF; rail share 1.0 -> "
              f"SATURATED; 500 uV std > {AMP_MAX_STD_UV:g} uV -> AMPLITUDE_RANGE")
    # Q03: impedance drift gate
    t_dr = np.arange(1250) / 250.0
    ramp_lp = 1500.0 * t_dr / 60.0
    drift_fires = bool(drifting_channels(ramp_lp[:, None], DRIFT_PP_UV)[0])
    alpha_lp = sp_signal.sosfilt(design_drift_lp_sos(fs), band_relax[:, 8])
    alpha_pp = float(alpha_lp.max() - alpha_lp.min())
    rep.check("Q03", "impedance-proxy drift: ramp detected, real alpha does not fire",
              drift_fires and alpha_pp < DRIFT_PP_UV,
              f"1500 uV/60 s ramp gives 5-s pp {ramp_lp.max() - ramp_lp.min():.0f} uV "
              f"(> {DRIFT_PP_UV:g}); 30 s of eyes-closed alpha through the 0.5 Hz "
              f"low-pass: pp {alpha_pp:.1f} uV")
    # Q04: pop detector + engine withhold during the hold
    block_pop = np.zeros((32, 10))
    block_pop[16:, 4] = 1500.0
    jump_pop = float(pop_jump_uv(block_pop)[4])
    blink_block = (-215.0 * np.exp(-0.5 * ((np.arange(32) / 250.0 - 0.06) / 0.09) ** 2))
    block_blink = blink_block[:, None] * posterior_alpha_gains()[None, :]
    jump_blink = float(np.max(pop_jump_uv(block_blink)))
    tt_mains = np.arange(32) / 250.0
    block_mains = (250.0 * np.sin(2.0 * np.pi * 50.0 * tt_mains))[:, None] \
        * np.ones((1, 10))
    pop_fires = bool(pop_isolated_jumps(block_pop, POP_JUMP_UV)[4])
    blink_quiet = not bool(pop_isolated_jumps(block_blink, POP_JUMP_UV).any())
    mains_quiet = not bool(pop_isolated_jumps(block_mains, POP_JUMP_UV).any())
    _rec_pop, res_pop = simulate(subject_m, 30.0, SEED_MODEL + 9,
                                 faults=Faults(pop_channels=(4,), pop_times_s=(10.0,),
                                               pop_amp_uv=1500.0),
                                 threshold_uv=4.0)
    hold_mask = (res_pop.hop_times_s > 10.0) & (res_pop.hop_times_s <= 10.0 + POP_HOLD_S)
    withheld_in_hold = bool(np.all(~res_pop.scored[hold_mask]))
    rep.check("Q04", "pop detector: step fires isolated; blinks and 50 Hz stay quiet",
              pop_fires and blink_quiet and mains_quiet and withheld_in_hold,
              f"pop jump {jump_pop:.0f} uV/sample isolated (limit {POP_JUMP_UV:g}); "
              f"blink slope {jump_blink:.1f}, 50 Hz slope "
              f"{float(pop_jump_uv(block_mains)[4]):.0f} uV/sample -> no pop; all hops "
              f"withheld for {POP_HOLD_S} s after a pop: {withheld_in_hold}")

    # ================================================================== 4 calibration and cohort study
    rep.section("Threshold calibration and cohort study")
    cohort_a = []
    for i in range(N_COHORT):
        rng = np.random.default_rng(SEED_COHORT_A + i)
        subject = sample_subject(rng)
        rec, res = simulate(subject, DURATION_SESSION_S, SEED_COHORT_A + i,
                            threshold_uv=6.0)
        cohort_a.append((rec, res))
    calibration = ThresholdCalibration.fit(cohort_a)
    threshold_uv = calibration.threshold_uv
    thr_off = threshold_uv * cfg.threshold_off_factor
    rep.metric("threshold_uv", threshold_uv)
    rep.metric("threshold_off_uv", thr_off)
    rep.metric("cal_youden_j", calibration.youden_j)
    rep.metric("cal_steady_tpr", calibration.tpr)
    rep.metric("cal_steady_fpr", calibration.fpr)
    rep.metric("cal_dprime", calibration.d_prime)
    sep_ratio = calibration.relax_median_uv / max(calibration.open_median_uv, 1e-9)
    rep.check("C01", "cohort A: threshold separates steady relax from eyes-open",
              calibration.fpr <= 0.02 and sep_ratio >= SEP_RATIO_MIN,
              f"threshold {threshold_uv:.2f} uV (off {thr_off:.2f}); steady TPR "
              f"{calibration.tpr:.3f}, FPR {calibration.fpr:.3f}; medians "
              f"{calibration.relax_median_uv:.2f} / {calibration.open_median_uv:.2f} uV "
              f"(ratio {sep_ratio:.2f}, limit {SEP_RATIO_MIN}); d' {calibration.d_prime:.2f}")
    rep.metric("cal_separation_ratio", sep_ratio)
    figures["calibration"] = (cohort_a, calibration, threshold_uv, thr_off)

    cohort_b = []
    for i in range(N_COHORT):
        rng = np.random.default_rng(SEED_COHORT_B + i)
        subject = sample_subject(rng)
        rec, res = simulate(subject, DURATION_SESSION_S, SEED_COHORT_B + i,
                            threshold_uv=threshold_uv)
        cohort_b.append((rec, res))
    det_b = [res.detection() for _, res in cohort_b]
    fa_b = [res.false_alarm() for _, res in cohort_b]
    det_pooled = (sum(d[1] for d in det_b), sum(d[2] for d in det_b))
    fa_pooled = (sum(f[1] for f in fa_b), sum(f[2] for f in fa_b))
    det_rate = det_pooled[0] / det_pooled[1]
    fa_rate = fa_pooled[0] / fa_pooled[1]
    withheld_clean = float(np.mean([res.withheld_frac for _, res in cohort_b]))
    switch_max = max(res.n_switches for _, res in cohort_b)
    rep.check("C02", f"held-out cohort B: detection rate >= {DET_LIMIT}",
              det_rate >= DET_LIMIT,
              f"{det_pooled[0]}/{det_pooled[1]} scored relax hops alerted "
              f"({det_rate:.1%}); per-session min "
              f"{min(d[0] for d in det_b if d[2]):.2f}")
    rep.check("C03", f"held-out cohort B: false-alarm rate <= {FA_LIMIT}",
              fa_rate <= FA_LIMIT,
              f"{fa_pooled[0]}/{fa_pooled[1]} scored eyes-open hops alerted "
              f"({fa_rate:.1%}); per-session max {max(f[0] for f in fa_b if f[2]):.2f}")
    rep.metric("cohortB_detection", det_rate)
    rep.metric("cohortB_false_alarm", fa_rate)
    rep.metric("cohortB_withheld_frac_mean", withheld_clean)
    rep.metric("cohortB_switch_max", switch_max)
    figures["cohortB"] = (cohort_b, det_b, fa_b)

    # C04/C05: session-length sweep with Bonferroni-corrected binomial evidence
    sweep = {}
    for length, seed_base, n_sessions in ((30.0, SEED_SWEEP_SHORT, N_SWEEP_SHORT),
                                          (120.0, SEED_SWEEP_LONG, N_SWEEP_LONG)):
        sessions = []
        for i in range(n_sessions):
            rng = np.random.default_rng(seed_base + i)
            subject = sample_subject(rng)
            rec, res = simulate(subject, length, seed_base + i,
                                threshold_uv=threshold_uv)
            sessions.append((rec, res))
        sweep[length] = sessions
    sweep[60.0] = cohort_b
    figures["sweep"] = sweep
    sweep_ok = True
    p_values = []
    for length in SWEEP_LENGTHS_S:
        dets = [res.detection() for _, res in sweep[length]]
        fas = [res.false_alarm() for _, res in sweep[length]]
        d_r = (sum(d[1] for d in dets), sum(d[2] for d in dets))
        f_r = (sum(f[1] for f in fas), sum(f[2] for f in fas))
        d_rate = d_r[0] / d_r[1]
        f_rate = f_r[0] / f_r[1] if f_r[1] else float("nan")
        sweep_ok &= d_rate >= SWEEP_DET_LIMIT and f_rate <= SWEEP_FA_LIMIT
        p_values.append(binom_p_below(f_r[0], f_r[1], SWEEP_FA_LIMIT))
        rep.metric(f"sweep_{int(length)}s_detection", d_rate)
        rep.metric(f"sweep_{int(length)}s_false_alarm", f_rate)
    alpha_bonf = bonferroni_alpha(0.05, len(SWEEP_LENGTHS_S))

    def _pooled_rate(sessions, method):
        pairs = [getattr(res, method)() for _r, res in sessions]
        hits = sum(p[1] for p in pairs)
        total = sum(p[2] for p in pairs)
        return hits / total if total else float("nan")

    det_text = ", ".join(f"{_pooled_rate(sweep[l], 'detection'):.2f}"
                         for l in SWEEP_LENGTHS_S)
    fa_text = ", ".join(f"{_pooled_rate(sweep[l], 'false_alarm'):.3f}"
                        for l in SWEEP_LENGTHS_S)
    rep.check("C04", "detection/false alarm hold at 30/60/120 s sessions", sweep_ok,
              f"detection {det_text}; false alarm {fa_text} at 30/60/120 s "
              f"(limits {SWEEP_DET_LIMIT}/{SWEEP_FA_LIMIT})")
    rep.check("C05", f"each length's FA < {SWEEP_FA_LIMIT} (binomial, Bonferroni "
                     f"{alpha_bonf:.3f})",
              all(p < alpha_bonf for p in p_values),
              "p " + ", ".join(f"{p:.2e}" for p in p_values)
              + f" (one-sided exact, alpha 0.05/{len(SWEEP_LENGTHS_S)})")
    rep.metric("bonferroni_alpha", alpha_bonf)

    design_seeds = set(range(SEED_DESIGN_START, SEED_DESIGN_STOP))
    report_seeds = [SEED_COHORT_A, SEED_COHORT_B, SEED_SWEEP_SHORT, SEED_SWEEP_LONG,
                    SEED_EDGE, SEED_MODEL, SEED_LATENCY]
    rep.check("C06", "reported seeds never used for tuning",
              all(seed not in design_seeds for seed in report_seeds),
              f"all report seeds outside the design block {SEED_DESIGN_START}-"
              f"{SEED_DESIGN_STOP - 1}")

    # ================================================================== 5 edge cases
    rep.section("Edge cases and conditions (each: detectable condition + status flag)")
    subject_e = sample_subject(np.random.default_rng(SEED_EDGE))
    edge = {}
    for i, (name, fault_kw, session_kw) in enumerate(EDGE_CASES):
        duration = session_kw.get("duration_s", DURATION_SESSION_S)
        rec, res = simulate(subject_e, duration, SEED_EDGE + i,
                            faults=Faults(**fault_kw), threshold_uv=threshold_uv)
        edge[name] = (rec, res)

    # E01: eyes-open suppression must NOT alert
    open_alerts = 0
    for i in range(N_OPEN_ONLY):
        _rec_o, res_o = simulate(subject_e, DURATION_SESSION_S, SEED_EDGE + 20 + i,
                                 open_block_s=DURATION_SESSION_S, relax_block_s=1.0,
                                 threshold_uv=threshold_uv)
        open_alerts += int(np.sum(res_o.alert))
    rep.check("E01", "eyes-open session: relaxation alert never engages",
              open_alerts == 0,
              f"{open_alerts} alert hops over {N_OPEN_ONLY} x 60 s eyes-open "
              f"(threshold {threshold_uv:.2f} uV above the steady eyes-open envelope)")

    res_e = edge["blink_storm"][1]
    blink_hops = int(np.sum((res_e.status_codes & int(Status.BLINK)) != 0))
    storm_alert_while_withheld = int(np.sum(res_e.alert & ~res_e.scored))
    rep.check("E02", "blink storm: BLINK flag, verdict withheld, no alert while blind",
              bool(res_e.session_status & Status.BLINK) and res_e.withheld_frac >= 0.15
              and blink_hops >= 50 and storm_alert_while_withheld == 0,
              f"status {res_e.session_status.name}; withheld {res_e.withheld_frac:.0%} "
              f"of hops (contamination > {cfg.blink_max_frac:.2f}); {blink_hops} BLINK "
              f"hops; alert shown while withheld: {storm_alert_while_withheld}")
    rep.metric("edge_blink_storm_withheld", res_e.withheld_frac)

    res_e = edge["dead_channel"][1]
    off_hops = int(np.sum((res_e.status_codes & int(Status.CHANNEL_OFF)) != 0))
    det_dead = res_e.detection()[0]
    usable_min = int(np.min(res_e.usable_channels[8:]))
    rep.check("E03", "one dead electrode: CHANNEL_OFF, excluded, verdict continues",
              bool(res_e.session_status & Status.CHANNEL_OFF) and off_hops >= 300
              and usable_min == 7 and res_e.withheld_frac <= 0.15
              and det_dead >= MAIN_DET_LIMIT,
              f"status {res_e.session_status.name}; {usable_min}/8 scoring electrodes "
              f"usable (C4 flat); withheld {res_e.withheld_frac:.0%}; detection "
              f"{det_dead:.2f} (limit {MAIN_DET_LIMIT})")
    rep.metric("edge_dead_channel_detection", det_dead)

    mains_results = {}
    for name in ("mains_50", "mains_60"):
        res_m = edge[name][1]
        mains_results[name] = (bool(res_m.session_status & Status.POWERLINE),
                               res_m.withheld_frac, res_m.detection()[0],
                               res_m.false_alarm()[0])
    ok_mains = all(flag and wf <= 0.15 and dr >= MAIN_DET_LIMIT
                   and far <= FA_LIMIT + 0.05
                   for flag, wf, dr, far in mains_results.values())
    rep.check("E04", "50/60 Hz mains: POWERLINE flagged, verdict kept, rates hold",
              ok_mains,
              "50 Hz: det %.2f, FA %.2f, withheld %.0f%%; 60 Hz: det %.2f, FA %.2f "
              "(the notches protect the alpha band)" % (
                  mains_results["mains_50"][2], mains_results["mains_50"][3],
                  100 * mains_results["mains_50"][1], mains_results["mains_60"][2],
                  mains_results["mains_60"][3]))

    res_e = edge["electrode_pop"][1]
    pop_hops = int(np.sum((res_e.status_codes & int(Status.ELECTRODE_POP)) != 0))
    pop_window = ((res_e.hop_times_s > 25.0) & (res_e.hop_times_s <= 25.0 + POP_HOLD_S))
    pop_withheld = bool(np.all(~res_e.scored[pop_window]))
    rep.check("E05", "electrode pop: ELECTRODE_POP, verdict withheld for the hold",
              bool(res_e.session_status & Status.ELECTRODE_POP) and pop_hops >= 8
              and pop_withheld,
              f"status {res_e.session_status.name}; {pop_hops} POP hops; all hops "
              f"withheld for {POP_HOLD_S} s after the 1500 uV step: {pop_withheld}")

    res_e = edge["saturation"][1]
    sat_hops = int(np.sum((res_e.status_codes & int(Status.SATURATED)) != 0))
    after = res_e.hop_times_s > 31.5
    rep.check("E06", "rail-saturated front end: SATURATED, verdict withheld",
              bool(res_e.session_status & Status.SATURATED) and sat_hops >= 200
              and bool(np.all(~res_e.scored[after])),
              f"status {res_e.session_status.name}; {sat_hops} SATURATED hops; no "
              f"scored verdict after 31.5 s (rails pinned from 30 s)")

    res_e = edge["impedance_drift"][1]
    drift_hops = int(np.sum((res_e.status_codes & int(Status.IMPEDANCE_DRIFT)) != 0))
    drift_before = bool(np.all((res_e.status_codes[:200] & int(Status.IMPEDANCE_DRIFT))
                               == 0))
    drift_after = bool(np.all(~res_e.scored[res_e.hop_times_s > 42.0]))
    rep.check("E07", "impedance drift: IMPEDANCE_DRIFT, verdict withheld once over limit",
              bool(res_e.session_status & Status.IMPEDANCE_DRIFT) and drift_hops >= 100
              and drift_before and drift_after,
              f"status {res_e.session_status.name}; {drift_hops} DRIFT hops; clean "
              f"before the 30 s ramp onset: {drift_before}; no verdict after 42 s "
              f"(5-s pp = 800x5/30 = 133 uV > {DRIFT_PP_UV:g}): {drift_after}")

    res_e = edge["too_short"][1]
    rep.check("E08", "10 s session (< 20 s minimum): TOO_SHORT, nothing scored",
              bool(res_e.session_status & Status.TOO_SHORT) and not res_e.scored.any()
              and not res_e.alert.any(),
              f"status {res_e.session_status.name}; 0 of {res_e.scored.size} hops "
              f"scored, no verdict shown - too short for the dwell logic to mean "
              f"anything")

    rng_d = np.random.default_rng(SEED_EDGE + 30)
    subj_d = drowsy_subject(sample_subject(rng_d))
    rec_d, res_d = simulate(subj_d, DURATION_SESSION_S, SEED_EDGE + 30,
                            open_block_s=1.0, relax_block_s=DURATION_SESSION_S,
                            start_open=False, threshold_uv=threshold_uv)
    drowsy_hops = int(np.sum((res_d.status_codes & int(Status.DROWSY)) != 0))
    alert_d = int(np.sum(res_d.alert))
    theta_d = float(np.median(res_d.theta_env_uv[res_d.scored]))
    rep.check("E09", "drowsiness (theta dominance): DROWSY, never relaxation",
              bool(res_d.session_status & Status.DROWSY) and drowsy_hops >= 200
              and alert_d == 0,
              f"status {res_d.session_status.name}; {drowsy_hops} DROWSY hops; alert "
              f"hops {alert_d} (theta envelope {theta_d:.1f} uV vs threshold "
              f"{threshold_uv:.2f} uV - theta leakage into 8-12 Hz must not count)")
    rep.metric("edge_drowsy_alert_hops", alert_d)

    rep.check("E10", f"alert stability: <= {ALERT_SWITCH_MAX} toggles per 60 s session",
              switch_max <= ALERT_SWITCH_MAX,
              f"max {switch_max} alert toggles over {N_COHORT} held-out sessions "
              f"(dwell + hysteresis working; the schedule has 3 state changes)")

    # ================================================================== 6 configuration validation
    rep.section("Configuration validation")
    invalid_cases = [
        lambda: EngineConfig(fs_hz=100.0),
        lambda: EngineConfig(block_s=2.0),
        lambda: EngineConfig(rms_window_s=0.05),
        lambda: EngineConfig(settle_s=0.3),
        lambda: EngineConfig(hysteresis_frac=1.0),
        lambda: EngineConfig(engage_dwell_s=-1.0),
        lambda: EngineConfig(min_scoring_channels=9),
        lambda: EngineConfig(min_session_s=0.0),
        lambda: EngineConfig(blink_detect_uv=0.0),
        lambda: EngineConfig(rail_frac_max=1.0),
        lambda: EngineConfig(drowsy_ratio=0.5, drowsy_release_ratio=0.6),
        lambda: EngineConfig(mains_ratio_threshold=0.0),
        lambda: validate_subject(Subject(alpha_rms_open_uv=0.1)),
        lambda: validate_subject(Subject(reactivity_ratio=20.0)),
        lambda: validate_subject(Subject(blink_sigma_s=0.5)),
        lambda: Faults(line_freq_hz=55.0, line_amp_uv=100.0),
        lambda: Faults(line_amp_uv=100.0),
        lambda: Faults(pop_channels=(1,)),
        lambda: Faults(noise_scale=0.0),
        lambda: Faults(drift_start_s=-1.0),
        lambda: build_schedule(-5.0),
        lambda: design_alpha_sos(20.0),
        lambda: design_notch_sos(250.0, (130.0,)),
        lambda: RmsConfig(rms_hop_s=1.0, rms_window_s=0.5),
        lambda: RollingRms(0, 10),
        lambda: AlertStateMachine(-1.0, 0.5, 0.125),
        lambda: AlphaEngine(ENGINE_CFG, 0.0),
        lambda: binom_p_below(3, 2, 0.5),
        lambda: bonferroni_alpha(0.05, 0),
        lambda: flat_channels(np.ones((4, 8))),
    ]
    invalid = 0
    for case in invalid_cases:
        try:
            case()
        except ValueError:
            invalid += 1
    rep.check("V01", "invalid configurations and parameters rejected",
              invalid == len(invalid_cases),
              f"{invalid}/{len(invalid_cases)} raised ValueError")

    # ================================================================== summary
    passed = sum(ok for _, ok in rep.results)
    print(f"\n{passed}/{len(rep.results)} checks passed")
    if make_plots:
        make_all_figures(IMG_DIR, figures, edge, (rec_d, res_d), threshold_uv, thr_off)
        print("figures written to docs/img/")
    return rep.results


def make_all_figures(img_dir: Path, figures: dict, edge: dict, drowsy_pair,
                     threshold_uv: float, thr_off: float):
    """Render the validation figures into docs/img/."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    img_dir.mkdir(parents=True, exist_ok=True)
    fs = FS_HZ

    # --- multi-channel trace: eyes-open blinks then eyes-closed relaxation
    cohort_b = figures["cohortB"][0]
    rec0, _res0 = cohort_b[0]
    fig, axes = plt.subplots(4, 1, figsize=(10, 7.5), sharex=True,
                             constrained_layout=True)
    order = ["FP1", "F4", "C4", "O2"]
    seg0, seg1 = int(4.0 * fs), int(24.0 * fs)
    tt = np.arange(seg0, seg1) / fs
    colors = ["#d62728", "#ff7f0e", "#2ca02c", "#1f77b4"]
    for ax, label, color in zip(axes, order, colors):
        idx = CHANNEL_LABELS.index(label)
        ax.plot(tt, rec0.data_uv[seg0:seg1, idx], lw=0.6, color=color)
        ax.set_ylabel(f"{label}\n(uV)")
        if label == "FP1":
            ax.axvspan(12.0, 32.0, color="#1f77b4", alpha=0.06)
    axes[0].set_title("One held-out session: eyes-open (blinks at FP1, spreading "
                      "frontally) then eyes-closed relaxation (12 s onward)")
    axes[-1].set_xlabel("time (s)")
    fig.savefig(img_dir / "multichannel_trace.png", dpi=140)
    plt.close(fig)

    # --- filter response: magnitude + group delay
    sos = design_alpha_sos(fs)
    sos_n = design_notch_sos(fs)
    fgrid = np.linspace(0.5, 40.0, 400)
    mag = response_db(np.vstack([sos_n, sos]), fgrid, fs)
    gd = float(group_delay_s(sos, np.array([10.0]), fs)[0])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
    ax1.plot(fgrid, mag, color="#1f77b4", lw=1.2)
    ax1.axvspan(8, 12, color="#2ca02c", alpha=0.15, label="8-12 Hz passband")
    for f in (6.5, 13.9):
        level = float(response_db(sos, np.array([f]), fs)[0])
        ax1.annotate(f"{f} Hz  {level:.0f} dB", (f, level), fontsize=8,
                     textcoords="offset points", xytext=(5, 10))
    ax1.set_ylim(-80, 5)
    ax1.set_xlabel("frequency (Hz)")
    ax1.set_ylabel("gain (dB)")
    ax1.set_title("Causal chain: 50/60 Hz notches + order-8 Butterworth 8-12 Hz")
    ax1.legend(fontsize=8, loc="lower right")
    gd_grid = group_delay_s(sos, np.linspace(8.4, 11.6, 24), fs)
    ax2.plot(np.linspace(8.4, 11.6, 24), gd_grid, "o-", ms=3, color="#d62728")
    ax2.axhline(gd, color="k", ls="--", lw=0.8, label=f"tau at 10 Hz = {gd:.2f} s")
    ax2.set_xlabel("frequency (Hz)")
    ax2.set_ylabel("group delay (s)")
    ax2.set_title("Selectivity costs latency: group delay of the band-pass")
    ax2.legend(fontsize=8)
    fig.savefig(img_dir / "filter_response.png", dpi=140)
    plt.close(fig)

    # --- RMS envelope with alert states for one held-out session
    res0 = cohort_b[0][1]
    fig, ax = plt.subplots(figsize=(10, 4.4), constrained_layout=True)
    ax.plot(res0.hop_times_s, res0.alpha_env_uv, color="#1f77b4", lw=1.0,
            label="posterior-weighted alpha envelope")
    ax.axhline(threshold_uv, color="#d62728", ls="--", lw=1.0,
               label=f"thr_on {threshold_uv:.2f} uV")
    ax.axhline(thr_off, color="#d62728", ls=":", lw=1.0,
               label=f"thr_off {thr_off:.2f} uV")
    ax.fill_between(res0.hop_times_s, 0, res0.alpha_env_uv.max() * 1.05,
                    where=~res0.scored, color="0.7", alpha=0.4, step="mid",
                    label="verdict withheld")
    ax.fill_between(res0.hop_times_s, 0, res0.alpha_env_uv.max() * 1.05,
                    where=res0.alert, color="#2ca02c", alpha=0.30, step="mid",
                    label="relaxation alert")
    ax.set_xlabel("time (s)")
    ax.set_ylabel("alpha envelope (uV rms)")
    ax.set_ylim(0, res0.alpha_env_uv.max() * 1.1)
    ax.set_title("Rolling RMS envelope, dwell + hysteresis alert, withheld verdicts "
                 "(held-out session)")
    ax.legend(fontsize=8, loc="upper right", ncols=2)
    fig.savefig(img_dir / "rms_envelope_alert.png", dpi=140)
    plt.close(fig)

    # --- cohort calibration + per-length rates
    cohort_a, calibration, thr, _off = figures["calibration"]
    steady_a = [(res.alpha_env_uv[steady_state_mask(res, 2.5)
                                    & (res.true_state_hops == int(State.RELAX))],
                 res.alpha_env_uv[steady_state_mask(res, 2.5)
                                  & (res.true_state_hops == int(State.EYES_OPEN))])
                for _rec, res in cohort_a]
    relax_vals = np.concatenate([r for r, _o in steady_a])
    open_vals = np.concatenate([o for _r, o in steady_a])
    sweep = figures["sweep"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
    bins = np.linspace(0, max(relax_vals.max(), open_vals.max()) * 1.02, 60)
    ax1.hist(open_vals, bins=bins, color="#ff7f0e", alpha=0.6,
             label="eyes-open (steady)")
    ax1.hist(relax_vals, bins=bins, color="#1f77b4", alpha=0.6,
             label="eyes-closed (steady)")
    ax1.axvline(calibration.threshold_uv, color="#d62728", ls="--",
                label=f"threshold {calibration.threshold_uv:.2f} uV")
    ax1.set_xlabel("alpha envelope (uV rms)")
    ax1.set_ylabel("hops")
    ax1.set_title(f"Cohort A (steady hops): Youden J {calibration.youden_j:.2f}, "
                  f"d' {calibration.d_prime:.2f}")
    ax1.legend(fontsize=8)
    det_rates, fa_rates = [], []
    for length in SWEEP_LENGTHS_S:
        dets = [res.detection() for _r, res in sweep[length]]
        fas = [res.false_alarm() for _r, res in sweep[length]]
        det_rates.append(sum(d[1] for d in dets) / sum(d[2] for d in dets))
        fa_rates.append(sum(f[1] for f in fas) / max(sum(f[2] for f in fas), 1))
    x = np.arange(len(SWEEP_LENGTHS_S))
    ax2.bar(x - 0.2, det_rates, 0.4, color="#2ca02c", label="detection rate")
    ax2.bar(x + 0.2, fa_rates, 0.4, color="#d62728", label="false-alarm rate")
    ax2.axhline(DET_LIMIT, color="#2ca02c", ls=":", lw=0.8)
    ax2.axhline(FA_LIMIT, color="#d62728", ls=":", lw=0.8)
    ax2.set_xticks(x, [f"{int(l)} s" for l in SWEEP_LENGTHS_S])
    ax2.set_ylim(0, 1.0)
    ax2.set_xlabel("session length")
    ax2.set_ylabel("rate")
    ax2.set_title("Held-out cohorts: detection and false-alarm rates by session length")
    ax2.legend(fontsize=8)
    fig.savefig(img_dir / "cohort_rates.png", dpi=140)
    plt.close(fig)

    # --- edge-case gallery
    rec_d, res_d = drowsy_pair
    panels = {
        "blink_storm": (edge["blink_storm"][0], edge["blink_storm"][1], 0, "raw"),
        "dead_channel": (edge["dead_channel"][0], edge["dead_channel"][1], 5, "raw"),
        "mains_50": (edge["mains_50"][0], edge["mains_50"][1], 2, "raw"),
        "electrode_pop": (edge["electrode_pop"][0], edge["electrode_pop"][1], 4, "raw"),
        "impedance_drift": (edge["impedance_drift"][0], edge["impedance_drift"][1], 6,
                            "raw"),
        "drowsy": (rec_d, res_d, 8, "env"),
    }
    titles = {
        "blink_storm": "blink storm x6 (FP1 raw, BLINK withholds)",
        "dead_channel": "dead C4 (CHANNEL_OFF, engine continues)",
        "mains_50": "50 Hz mains 250 uV (POWERLINE, verdict kept)",
        "electrode_pop": "electrode pop 1500 uV at C3 (withheld)",
        "impedance_drift": "impedance drift ramp at P3 (withheld)",
        "drowsy": "drowsiness: theta dominance (DROWSY, no alert)",
    }
    fig, axes = plt.subplots(3, 2, figsize=(11, 8), constrained_layout=True)
    for ax, name in zip(axes.ravel(), panels):
        rec, res, ch, mode = panels[name]
        if mode == "raw":
            data = rec.data_uv[:, ch]
            ax.plot(np.arange(data.size) / fs, data, lw=0.5, color="#1f77b4")
            ax.set_ylabel("uV")
        else:
            ax.plot(res.hop_times_s, res.alpha_env_uv, lw=0.8, color="#1f77b4",
                    label="alpha env")
            ax.plot(res.hop_times_s, res.theta_env_uv, lw=0.8, color="#9467bd",
                    label="theta env")
            ax.axhline(res.thr_on_uv, color="#d62728", ls="--", lw=0.8)
            ax.set_ylabel("uV rms")
            ax.legend(fontsize=7)
        ax.set_title(f"{titles[name]}\nstatus {res.session_status.name}", fontsize=9)
    for ax in axes[-1]:
        ax.set_xlabel("time (s)")
    fig.suptitle("Edge cases: every condition ends in a flag; the verdict is withheld "
                 "when the signal cannot support one")
    fig.savefig(img_dir / "edge_cases.png", dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-plot", action="store_true", help="skip the figures")
    args = parser.parse_args(argv)
    results = run_checks(make_plots=not args.no_plot)
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
