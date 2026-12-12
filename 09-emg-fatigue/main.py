"""Validation script for the surface-EMG fatigue monitor (simulation only; no hardware, no human data).

Simulates sustained isometric contractions on a synthetic motor-unit pool whose action
potentials propagate with a conduction velocity that falls as fatigue accumulates, tracks the
per-channel spectrum with an STFT, fits robust MNF/MDF trends, fuses the high-density array
into a calibrated fatigue index, and withholds the verdict whenever the recording cannot
support one. Then checks the physiology, the signal chain, the fatigue estimation and every
detectable condition. Prints one PASS/FAIL line per check plus METRIC lines and saves the
figures to docs/img/. Exit code 0 means every check passed.

    python3 main.py            # full run with figures
    python3 main.py --no-plot  # checks only

The fatigue study follows the measurement convention of the classic sustained-contraction
literature (downward MNF/MDF drift as the fatigue marker, SENIAM-style recording geometry)
and the SHAPE of IEC 80601-2-40 (detectable conditions, no reading shown when the signal
cannot support one) on synthetic subjects only: the numbers describe this model, not any
device, and are not a compliance claim.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from emg_fatigue import (
    DETACH_PP_UV, DROPOUT_RMS_UV, DURATION_S, FATIGUE_BETA, FS_HZ, Faults,
    LAMBDA_REF_40_PER_S, N_CHANNELS, NOTCH_FREQS_HZ, Recording, SimConfig, SpectralConfig,
    Status, Subject, analyze_fatigue, artefact_mask, band_kernel_stats, bonferroni_alpha,
    channel_kernels, conduction_velocity_m_s, error_bands, fatigue_at, firing_rates_hz,
    line_ratio, muap_spatial_profiles, sample_subject, solve_drive,
    spectral_moments, stft_psd, theil_sen_slope, total_force_norm, window_mnf_mdf,
    window_rms_uv,
)
from emg_fatigue import analyze, filters, metrics, physiology, spectral, synth

# ----------------------------------------------------------------------------------------
# Configuration: every constant and seed used by the checks
# ----------------------------------------------------------------------------------------
DURATION_CHECK_S = DURATION_S       # 36 s sustained contraction for the study recordings
N_COHORT = 20                       # synthetic subjects per cohort (calibration + held-out)
DOSE_PCTS = (20.0, 40.0, 60.0, 80.0)   # sustained target levels of the dose-response check
DOSE_REPS = 3                       # recordings per level
LAMBDA_MULTS = (0.4, 0.7, 1.0, 1.5)    # planted-rate multipliers at fixed 50 %MVC
MULT_REPS = 2                       # recordings per multiplier
RETEST_REPEATS = 10                 # repeat recordings of one fixed subject
FI_SINGLE_LIMIT = 0.40              # single healthy contraction: |measured-planted|/planted
CAL_MEAN_LIMIT = 0.08               # held-out cohort: |mean relative error| of the calibrated index
CAL_SD_LIMIT = 0.20                 # held-out cohort: SD of the relative error
CAL_BAND_LIMIT = 0.15               # worst of 3 dose bands: |mean relative error|
RETEST_CV_LIMIT = 0.10              # test-retest: SD/mean of the measured index over seeds
DOSE_RHO_MIN = 0.90                 # Spearman rho of measured index vs %MVC (monotone dose-response)
MULT_RHO_MIN = 0.90                 # |Spearman rho| of CV drop / MNF slope vs planted rate
EDGE_FI_LIMIT = 0.20                # flagged-but-readable edge cases: index shift vs clean run
EDGE_FI_LIMIT_DROPOUT = 0.25        # dropout removes 2 of 6 channels: wider allowance
TS_CORRUPTION_HZ = 20.0             # corrupted-window robustness: 2 windows shifted by this
TS_ROBUST_LIMIT = 0.02              # Theil-Sen slope must stay within 2% of the clean slope

# Seeds. 8090-8099 were used while choosing the analyzer thresholds and these check limits
# (edge-case amplitudes, error allowances); every reported result uses seeds that played no
# part in any choice. Cohort A 8101 (simulations 13101+i), cohort B 8102 (13102+i), edge
# cases 8203+i, test-retest 8104+i, model/signal checks 8105+i, dose-response 8106+i,
# multiplier sweep 8300+i - none inside the forbidden design block.
SEED_DESIGN_START, SEED_DESIGN_STOP = 8090, 8100   # threshold-design seeds (tuning only)
SEED_COHORT_A = 8101                # calibration cohort: the linear index calibration (eq. 32)
SEED_COHORT_B = 8102                # held-out validation cohort (never used for tuning)
SEED_REPEAT = 8104                  # test-retest repeats
SEED_MODEL = 8105                   # physiology / signal-chain spot checks
SEED_DOSE = 8106                    # dose-response sweep
SEED_EDGE = 8203                    # edge-case demonstrations
SEED_MULTIPLIER = 8300              # planted-rate multiplier sweep

IMG_DIR = Path(__file__).resolve().parent / "docs" / "img"

EDGE_CASES = [
    # (name, faults, config overrides) - one recording each, seeded SEED_EDGE + index
    ("powerline_50", dict(line_freq_hz=50.0, line_amp_uv=300.0), {}),
    ("powerline_60", dict(line_freq_hz=60.0, line_amp_uv=300.0), {}),
    ("motion_moderate", dict(motion_taps_s=(10.0, 22.0), motion_amp_uv=600.0), {}),
    ("motion_severe", dict(motion_taps_s=tuple(np.arange(3.0, 35.0, 2.4)),
                           motion_amp_uv=600.0), {}),
    ("ecg_crosstalk", dict(ecg_amp_uv=2000.0), {}),
    ("detach_1", dict(detach_channels=(2,)), {}),
    ("dropout_2", dict(dropout_channels=(1, 4)), {}),
    ("low_snr_flag", dict(noise_scale=8.0), {}),
    ("low_snr_severe", dict(noise_scale=35.0), {}),
    ("exhaustion", dict(exhaustion_s=20.0), {}),
    ("too_short", dict(), dict(duration_s=6.0)),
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
        print(f"  {check_id} {description:<52s} {detail:<44s} {'PASS' if passed else 'FAIL'}")

    @staticmethod
    def info(text):
        print(f"      info: {text}")

    @staticmethod
    def metric(name, value):
        print(f"METRIC {name} {value:.6g}")


def print_configuration():
    print("Configuration")
    print(f"  recording: {N_CHANNELS} channels (IED 10 mm linear array around the innervation zone), "
          f"{FS_HZ:g} Hz, {DURATION_CHECK_S:g} s contractions, ADC step 0.15 uV, rails +/- 5 mV, "
          f"input noise 2 uV sd")
    print(f"  pool: 40 active + 12 background motor units, conduction velocity 3.0-5.6 m/s "
          f"(size-ordered), firing 8-32 Hz onion-shell, dose-response lambda = "
          f"{LAMBDA_REF_40_PER_S} /s at 40 %MVC x (%MVC/40)^{FATIGUE_BETA}")
    print(f"  signal chain: 20 Hz high-pass, notches at {'/'.join(f'{f:g}' for f in NOTCH_FREQS_HZ)} Hz "
          f"(Q 30), 450 Hz low-pass (all zero-phase SOS); STFT Hann 0.512 s / 50% overlap / "
          f"nfft 2048, band 20-400 Hz; Theil-Sen trends; array consensus = median channel index")
    print(f"  gates: detach if sub-Hz drift pp > {DETACH_PP_UV:g} uV or RMS > 8x array median; dropout "
          f"if RMS < {DROPOUT_RMS_UV:g} uV; artefact window > 50% masked, flag at 2%, withhold at 30%; "
          f"SNR flag < 22 dB, withhold < 12 dB; agreement >= 60% of channels within 35% of the median")
    print(f"  cohorts: {N_COHORT} synthetic subjects each; linear calibration (eq. 32) fitted on cohort A "
          f"(seed {SEED_COHORT_A}), validated on held-out cohort B (seed {SEED_COHORT_B}); limits: "
          f"|mean rel err| <= {CAL_MEAN_LIMIT}, SD <= {CAL_SD_LIMIT}, worst of 3 dose bands <= "
          f"{CAL_BAND_LIMIT}")
    print(f"  seeds: thresholds and limits chosen on design seeds {SEED_DESIGN_START}-{SEED_DESIGN_STOP - 1}; "
          f"cohort A {SEED_COHORT_A}, cohort B {SEED_COHORT_B}, edge cases {SEED_EDGE}, repeats "
          f"{SEED_REPEAT}, model checks {SEED_MODEL}, dose {SEED_DOSE}, multiplier sweep {SEED_MULTIPLIER} "
          f"- reported results use no design seed")


def simulate(subject: Subject, seed: int, faults: Faults | None = None,
             config: SimConfig | None = None):
    """One contraction + analysis; returns (SimulationResult, EmgResult)."""
    result = synth.run_contraction(subject, seed=seed, faults=faults, config=config)
    return result, analyze_fatigue(result.recording)


def relative_error(estimate: float, truth: float) -> float:
    return (estimate - truth) / truth


def make_subjects(n: int, seed: int) -> list[Subject]:
    """One cohort of synthetic subjects (target U(20, 80) %MVC, dose-response law)."""
    rng = np.random.default_rng(seed)
    return [sample_subject(rng) for _ in range(n)]


def run_checks(make_plots=True):
    rep = Report()
    print("EMG muscle-fatigue monitor 09 - main.py (synthetic contractions; simulation only, "
          "no hardware, no human data, no compliance claim)")
    print_configuration()
    figures = {}

    # ================================================================== 1 physiology and signal model
    rep.section("Physiology and signal model")
    subject = sample_subject(np.random.default_rng(SEED_MODEL), pct_mvc=60.0)
    cfg = SimConfig()
    z_mm = synth.spatial_grid_mm(cfg, subject)
    profiles = muap_spatial_profiles(subject, z_mm)
    kernel_len = 220
    v_fast = subject.cv0_m_s
    v_slow = 0.8 * subject.cv0_m_s
    k_fast = channel_kernels(subject, profiles, z_mm, v_fast, cfg, kernel_len)
    k_slow = channel_kernels(subject, profiles, z_mm, v_slow, cfg, kernel_len)
    big_units = np.argsort(subject.amp_uv)[-3:]
    mnf_ratios = []
    for k in big_units:
        m_fast, _ = band_kernel_stats(k_fast[k, 1], FS_HZ, (20.0, 400.0))
        m_slow, _ = band_kernel_stats(k_slow[k, 1], FS_HZ, (20.0, 400.0))
        mnf_ratios.append(m_slow / m_fast)
    mnf_ratios = np.array(mnf_ratios)
    ch_far = int(np.argmax(np.abs(cfg.channel_offsets_mm)))
    tp_fast = float(np.argmax(np.abs(k_fast[big_units[-1], ch_far])))
    tp_slow = float(np.argmax(np.abs(k_slow[big_units[-1], ch_far])))
    scaling_ok = bool(np.all(np.abs(mnf_ratios - 0.8) <= 0.03))
    rep.check("P01", "MUAP kernel: spectrum and time scale with conduction velocity",
              scaling_ok and abs(tp_slow - 1.25 * tp_fast) <= 1.5,
              f"MNF ratio at 0.8 v0: {', '.join(f'{r:.3f}' for r in mnf_ratios)} (0.800 +/- 0.03); "
              f"peak lag {tp_fast:.0f} -> {tp_slow:.0f} samples (1.25x +/- 1.5)")
    rep.metric("kernel_mnf_ratio_worst", float(np.max(np.abs(mnf_ratios - 0.8))))

    t_tone = np.arange(0.0, 3.0, 1.0 / FS_HZ)
    two_tone = (np.sin(2 * np.pi * 80.0 * t_tone)
                + 0.5 * np.sin(2 * np.pi * 160.0 * t_tone))
    spec_cfg = SpectralConfig()
    times_t, mnf_t, mdf_t = window_mnf_mdf(two_tone, FS_HZ, spec_cfg)
    tone_err = max(float(np.max(np.abs(mnf_t - 96.0))), float(np.max(np.abs(mdf_t - 80.0))))
    rep.check("P02", "STFT moments of 80 Hz + 0.5x(160 Hz) tones",
              tone_err <= 2.0,
              f"MNF {np.mean(mnf_t):.2f} Hz (96.00), MDF {np.mean(mdf_t):.2f} Hz (80.00), "
              f"worst window error {tone_err:.2f} Hz")
    rep.metric("two_tone_moment_err_hz", tone_err)

    rates_low = firing_rates_hz(0.5, subject, np.zeros(subject.n_mu))
    theta = subject.size
    hand = 8.0 + 24.0 * (0.5 - theta) / (1.0 - theta)
    hand = np.where(0.5 >= theta, np.clip(hand, 8.0, 32.0), 0.0)
    rates_sat = firing_rates_hz(1.05, subject, np.zeros(subject.n_mu))
    firing_err = float(np.max(np.abs(rates_low - hand)))
    rep.check("P03", "onion-shell firing law: hand-computed rates, saturation clip",
              firing_err <= 1e-9 and float(np.max(rates_sat)) <= 32.0 + 1e-9,
              f"worst rate error at D = 0.5: {firing_err:.1e} Hz (hand equation 4); "
              f"max rate at D = 1.05: {np.max(rates_sat):.2f} Hz (R_MAX 32)")
    rep.metric("firing_law_err_hz", firing_err)

    fat_half = np.full(subject.n_mu, 0.3)
    v_model = conduction_velocity_m_s(subject, fat_half)
    v_hand = subject.cv0_m_s * (1.0 - 0.3)
    fat_cap = np.full(subject.n_mu, physiology.FATIGUE_CAP)
    v_capped = conduction_velocity_m_s(subject, fat_cap)
    cv_err = float(np.max(np.abs(v_model - v_hand)))
    rep.check("P04", "conduction-velocity model v = v0 (1 - fatigue), 50% floor",
              cv_err <= 1e-12 and float(np.min(v_capped / subject.cv0_m_s)) >= 0.5 - 1e-12,
              f"worst model error {cv_err:.1e} m/s at fatigue 0.3; at the fatigue cap the floor is "
              f"{np.min(v_capped / subject.cv0_m_s):.3f} x v0 (0.500)")

    f_mvc = physiology.mvc_force_norm(subject)
    drive_errs = []
    for target in (0.2, 0.5, 0.8):
        drive = solve_drive(subject, target, np.zeros(subject.n_mu))
        drive_errs.append(abs(total_force_norm(subject, drive, np.zeros(subject.n_mu)) / f_mvc - target))
    servo_rng = np.random.default_rng(SEED_MODEL + 1)
    servo = physiology.run_servo(subject, 12.0, servo_rng)
    mid = (servo.time_s >= 4.0) & (servo.time_s <= 10.0)
    force_mean = float(np.mean(servo.force_frac[mid]))
    servo_rng2 = np.random.default_rng(SEED_MODEL + 2)
    servo_ex = physiology.run_servo(subject, 12.0, servo_rng2, exhaustion_s=6.0)
    late = servo_ex.time_s >= 10.0
    rep.check("P05", "force servo: bisection targets, hold, exhaustion sag",
              max(drive_errs) <= 1e-3 and abs(force_mean - 0.6) <= 0.03
              and float(np.max(servo_ex.force_frac[late])) < 0.85 * 0.6,
              f"target errors {max(drive_errs):.1e} (limit 1e-3); held force {force_mean:.3f} "
              f"(target 0.600 +/- 0.03); exhausted force {np.max(servo_ex.force_frac[late]):.3f} "
              f"< 0.510 after the drive cap collapses")
    rep.metric("servo_hold_err", abs(force_mean - 0.6))

    result_ref, res_ref = simulate(subject, seed=SEED_MODEL)
    pl = result_ref.planted
    cv_drop_planted = (pl.cv0_pool_m_s - pl.cv_end_pool_m_s) / pl.cv0_pool_m_s
    lambda_mean_t = subject.lambda_subj_per_s * DURATION_CHECK_S
    rep.check("P06", "planted truth: pool CV drop matches the dose law over the contraction",
              0.65 * lambda_mean_t <= cv_drop_planted <= 1.35 * lambda_mean_t
              and 3.0 <= pl.cv0_pool_m_s <= 5.6,
              f"pool CV {pl.cv0_pool_m_s:.2f} -> {pl.cv_end_pool_m_s:.2f} m/s "
              f"({cv_drop_planted:.1%} drop vs {lambda_mean_t:.1%} planted mean dose, "
              f"size-boost weighting)")
    rep.metric("planted_cv_drop_frac", cv_drop_planted)

    result_t, res_t = simulate(subject, seed=SEED_MODEL)
    same = (np.array_equal(result_t.recording.data_uv, result_ref.recording.data_uv)
            and res_t.raw_fatigue_index_per_s == res_ref.raw_fatigue_index_per_s)
    result_d, res_d = simulate(subject, seed=SEED_MODEL + 1)
    differs = not np.array_equal(result_d.recording.data_uv, result_ref.recording.data_uv)
    rep.check("P07", "same seed reproduces the recording exactly, a new seed differs",
              same and differs, "bit-identical re-run; new seed re-rolls spikes and noise")

    # ================================================================== 2 signal chain
    rep.section("Signal chain")
    chain_sos = np.vstack([filters.design_hp(FS_HZ)]
                          + [filters._notch_sos(f, FS_HZ) for f in NOTCH_FREQS_HZ]
                          + [filters.design_lp(FS_HZ)])
    probe_freqs = np.array([10.0, 50.0, 60.0, 150.0, 200.0, 300.0, 490.0])
    resp = filters.response_db(chain_sos, probe_freqs, FS_HZ)
    resp = {f: float(r) for f, r in zip(probe_freqs, resp)}
    chain_ok = (resp[150.0] >= -1.0 and resp[200.0] >= -1.0 and resp[300.0] >= -1.0
                and resp[10.0] <= -20.0 and resp[50.0] <= -25.0 and resp[60.0] <= -25.0
                and resp[490.0] <= -4.0)
    rep.check("S01", "filter chain: flat band, mains and band edges rejected",
              chain_ok,
              f"150/200/300 Hz {resp[150.0]:.2f}/{resp[200.0]:.2f}/{resp[300.0]:.2f} dB; "
              f"10 Hz {resp[10.0]:.1f}, 50 Hz {resp[50.0]:.0f}, 60 Hz {resp[60.0]:.0f}, "
              f"490 Hz {resp[490.0]:.1f} dB")
    rep.metric("chain_150hz_db", resp[150.0])
    rep.metric("chain_10hz_db", resp[10.0])
    rep.metric("chain_490hz_db", resp[490.0])

    rng_chain = np.random.default_rng(SEED_MODEL + 3)
    sos_bp = __import__("scipy").signal.butter(4, [20.0, 400.0], btype="bandpass",
                                               fs=FS_HZ, output="sos")
    emg_stand_in = 60.0 * __import__("scipy").signal.sosfiltfilt(
        sos_bp, rng_chain.normal(0.0, 1.0, int(20 * FS_HZ)))
    t_line = np.arange(emg_stand_in.size) / FS_HZ
    cfg_an = analyze.AnalysisConfig(fs_hz=FS_HZ)

    def detector_ratio(x_uv):
        freqs, psd = analyze._welch_psd(filters.highpass_uv(x_uv, FS_HZ), FS_HZ)
        return line_ratio(psd, freqs, cfg_an)[0]

    ratio_clean = detector_ratio(emg_stand_in)
    ratio_50 = detector_ratio(emg_stand_in + 300.0 * np.sin(2 * np.pi * 50.0 * t_line))
    ratio_60 = detector_ratio(emg_stand_in + 300.0 * np.sin(2 * np.pi * 60.0 * t_line + 1.0))
    rep.check("S02", "mains detector: clean quiet, 50 and 60 Hz flagged",
              ratio_clean < 6.0 and ratio_50 > 100.0 and ratio_60 > 100.0,
              f"line ratio clean {ratio_clean:.2f} (< 6), +50 Hz {ratio_50:.0f}, "
              f"+60 Hz {ratio_60:.0f} (> 100)")
    rep.metric("line_ratio_clean", ratio_clean)
    rep.metric("line_ratio_50hz", ratio_50)

    x_with_line = emg_stand_in + 300.0 * np.sin(2 * np.pi * 50.0 * t_line + 0.7)
    x_notched = filters.preprocess_channel_uv(x_with_line, FS_HZ)
    x_clean_pre = filters.preprocess_channel_uv(emg_stand_in, FS_HZ)
    rms_line = float(np.sqrt(np.mean(x_notched ** 2)))
    rms_clean = float(np.sqrt(np.mean(x_clean_pre ** 2)))
    notch_resid = rms_line / rms_clean - 1.0
    rep.check("S03", "notches remove the mains tone from the analysis chain",
              abs(notch_resid) <= 0.05,
              f"RMS with 300 uV 50 Hz after notching {rms_line:.2f} uV vs clean {rms_clean:.2f} uV "
              f"({notch_resid:+.1%}, limit 5%)")
    rep.metric("notch_residual_frac", notch_resid)

    burst = synth.motion_waveform_uv(
        t_line, Faults(motion_taps_s=(10.0,), motion_amp_uv=2000.0), np.random.default_rng(1))
    x_tap = emg_stand_in + burst
    mask = artefact_mask(filters.preprocess_channel_uv(x_tap, FS_HZ), FS_HZ)
    burst_core = slice(int(9.8 * FS_HZ), int(10.2 * FS_HZ))
    dilated = (bool(mask[int(9.55 * FS_HZ):int(9.7 * FS_HZ)].any())
               and bool(mask[int(10.3 * FS_HZ):int(10.45 * FS_HZ)].any()))
    quiet_window = slice(int(14.0 * FS_HZ), int(18.0 * FS_HZ))
    mask_clean = artefact_mask(x_clean_pre, FS_HZ)
    rep.check("S04", "artefact mask covers a tap burst, quiet EMG stays clean",
              float(np.mean(mask[burst_core])) >= 0.95 and dilated
              and float(np.mean(mask[quiet_window])) <= 0.01
              and float(np.mean(mask_clean)) <= 0.01,
              f"masked share in the burst core {np.mean(mask[burst_core]):.0%} (>= 95%), dilation "
              f"past the burst {dilated}, quiet stretch {np.mean(mask[quiet_window]):.2%}, "
              f"clean EMG {np.mean(mask_clean):.2%} (<= 1%)")
    rep.metric("mask_burst_share", float(np.mean(mask[burst_core])))

    ecg_wave = synth.ecg_waveform_uv(
        t_line, Faults(ecg_amp_uv=2000.0), np.random.default_rng(2))
    ecg_detected = analyze.detect_ecg(filters.preprocess_channel_uv(
        emg_stand_in + ecg_wave, FS_HZ), FS_HZ)
    emg_only = analyze.detect_ecg(filters.preprocess_channel_uv(emg_stand_in, FS_HZ), FS_HZ)
    spike_times = np.arange(5.0, 20.0, 1.0)
    x_spikes = emg_stand_in.copy()
    for ts_ in spike_times:
        i0 = int(ts_ * FS_HZ)
        x_spikes[i0:i0 + 8] += 900.0 * np.hanning(8)
    regular = analyze.detect_ecg(filters.preprocess_channel_uv(x_spikes, FS_HZ), FS_HZ)
    x_irregular = emg_stand_in.copy()
    rng_irr = np.random.default_rng(4)
    t_spike = 3.0
    while t_spike < 19.0:
        i0 = int(t_spike * FS_HZ)
        x_irregular[i0:i0 + 8] += 900.0 * np.hanning(8)
        t_spike += float(rng_irr.uniform(0.3, 1.9))
    irregular = analyze.detect_ecg(filters.preprocess_channel_uv(x_irregular, FS_HZ), FS_HZ)
    rep.check("S05", "ECG-crosstalk detector: cardiac train found, EMG and stochastic taps not",
              ecg_detected and not emg_only and not irregular and regular,
              f"ECG on EMG {ecg_detected}, plain EMG {emg_only}, 1 Hz regular taps {regular}, "
              f"irregular taps {irregular}")

    snr_by_scale = {}
    for scale in (1.0, 4.0, 16.0):
        result_n, _ = simulate(subject, seed=SEED_MODEL + 4,
                               faults=Faults(noise_scale=scale))
        x_pre = filters.preprocess_channel_uv(result_n.recording.data_uv[0], FS_HZ)
        snr_by_scale[scale] = analyze.estimate_snr_db(x_pre, FS_HZ)
    snr_ok = (snr_by_scale[1.0] > snr_by_scale[4.0] > snr_by_scale[16.0]
              and snr_by_scale[1.0] - snr_by_scale[16.0] >= 8.0)
    rep.check("S06", "SNR estimator falls monotonically as sensor noise grows",
              snr_ok,
              f"noise x1 {snr_by_scale[1.0]:.1f} dB, x4 {snr_by_scale[4.0]:.1f} dB, "
              f"x16 {snr_by_scale[16.0]:.1f} dB (drop {snr_by_scale[1.0] - snr_by_scale[16.0]:.1f} dB)")

    nper = int(round(0.512 * FS_HZ))
    hop = int(round(0.256 * FS_HZ))
    n_win_expect = 1 + (3000 - nper) // hop
    grid_ok = (times_t.size == n_win_expect
               and abs(times_t[0] - nper / 2 / FS_HZ) < 1e-9
               and abs(times_t[-1] - ((n_win_expect - 1) * hop + nper / 2) / FS_HZ) < 1e-9)
    rms_const = window_rms_uv(np.full(3000, 3.0), FS_HZ, spec_cfg)[1]
    rms_sine = window_rms_uv(2.0 * np.sin(2 * np.pi * 100.0 * t_tone), FS_HZ, spec_cfg)[1]
    rep.check("S07", "STFT grid and window RMS hand-computed",
              grid_ok and float(np.max(np.abs(rms_const - 3.0))) < 1e-9
              and abs(float(np.mean(rms_sine)) - np.sqrt(2.0)) <= 0.02 * np.sqrt(2.0),
              f"{n_win_expect} windows for 3 s (times {times_t[0]:.3f}..{times_t[-1]:.3f} s); "
              f"RMS(const 3) {np.max(rms_const):.1f}, RMS(2 uV sine) {np.mean(rms_sine):.3f} "
              f"(2/sqrt(2) = {np.sqrt(2.0):.3f})")

    x_fit = np.arange(20) * 0.256 + 0.256
    y_fit = 145.0 - 0.62 * x_fit
    y_fit[[5, 13]] += TS_CORRUPTION_HZ
    # module-qualified call on purpose: the negative gate's slope-estimator mutant must be
    # visible to this check
    slope_robust = metrics.theil_sen_slope(x_fit, y_fit)[0]
    slope_ols = float(np.polyfit(x_fit, y_fit, 1)[0])
    robust_ok = abs(slope_robust + 0.62) <= TS_ROBUST_LIMIT * 0.62
    rep.check("S08", "trend estimator survives 2 corrupted windows out of 20",
              robust_ok,
              f"Theil-Sen slope {slope_robust:.4f} vs clean -0.6200 Hz/s "
              f"({abs(slope_robust + 0.62) / 0.62:.1%}, limit {TS_ROBUST_LIMIT:.0%}); "
              f"least squares would give {slope_ols:.4f} "
              f"({abs(slope_ols + 0.62) / 0.62:.1%})")
    rep.metric("ts_robust_err_frac", abs(slope_robust + 0.62) / 0.62)

    # ================================================================== 3 fatigue estimation
    rep.section("Fatigue estimation on simulated contractions")
    subject60 = sample_subject(np.random.default_rng(SEED_MODEL), pct_mvc=60.0)
    planted60 = result_ref.planted.fatigue_index_per_s
    rel60 = relative_error(res_ref.raw_fatigue_index_per_s, planted60)
    no_withhold = not (res_ref.status & (Status.TOO_SHORT | Status.LOW_SNR | Status.DETACHMENT
                                         | Status.CHANNEL_DROPOUT | Status.TASK_EXHAUSTED
                                         | Status.NO_FINDING | Status.LOW_AGREEMENT))
    rep.check("F01", "healthy contraction: index recovers the planted fatigue rate",
              no_withhold and res_ref.has_verdict and abs(rel60) <= FI_SINGLE_LIMIT
              and res_ref.mnf_slope_hz_per_s < 0 and res_ref.mdf_slope_hz_per_s < 0,
              f"planted {planted60:.5f} /s, measured {res_ref.raw_fatigue_index_per_s:.5f} /s "
              f"({rel60:+.1%}, limit {FI_SINGLE_LIMIT:.0%}); MNF slope "
              f"{res_ref.mnf_slope_hz_per_s:.3f}, MDF {res_ref.mdf_slope_hz_per_s:.3f} Hz/s; "
              f"status {res_ref.status.name}")
    rep.metric("fi_single_rel_err", rel60)
    rep.metric("fi_single_mnf0_hz", res_ref.mnf0_hz)
    figures["spectral_tracking"] = (result_ref.recording, spec_cfg)

    dose_fi = np.zeros((len(DOSE_PCTS), DOSE_REPS))
    dose_planted = np.zeros((len(DOSE_PCTS), DOSE_REPS))
    for li, pct in enumerate(DOSE_PCTS):
        for ri in range(DOSE_REPS):
            subj_d = sample_subject(np.random.default_rng(SEED_DOSE + li), pct_mvc=pct)
            result_d, res_d = simulate(subj_d, seed=SEED_DOSE + li * DOSE_REPS + ri)
            dose_fi[li, ri] = res_d.raw_fatigue_index_per_s
            dose_planted[li, ri] = result_d.planted.fatigue_index_per_s
    dose_med = np.median(dose_fi, axis=1)
    dose_monotone = bool(np.all(np.diff(dose_med) > 0.0))
    rho_dose = metrics.spearman_rho(np.repeat(DOSE_PCTS, DOSE_REPS), dose_fi.ravel())
    rep.check("F02", "dose-response: measured index rises monotonically with %MVC",
              dose_monotone and rho_dose >= DOSE_RHO_MIN,
              f"median index {', '.join(f'{m:.5f}' for m in dose_med)} /s at "
              f"{'/'.join(f'{p:g}' for p in DOSE_PCTS)} %MVC; Spearman rho {rho_dose:.3f} "
              f"(limit {DOSE_RHO_MIN})")
    rep.metric("dose_rho", rho_dose)
    for li, pct in enumerate(DOSE_PCTS):
        rep.metric(f"dose_median_fi_{int(pct)}mvc", dose_med[li])

    mult_cvdrop, mult_slope, mult_fi = [], [], []
    for mi, mult in enumerate(LAMBDA_MULTS):
        for ri in range(MULT_REPS):
            subj_m = sample_subject(np.random.default_rng(SEED_MULTIPLIER + mi), pct_mvc=50.0)
            lam = LAMBDA_REF_40_PER_S * (50.0 / 40.0) ** FATIGUE_BETA * mult
            subj_m = replace(subj_m, lambda_subj_per_s=lam)
            result_m, res_m = simulate(subj_m, seed=SEED_MULTIPLIER + mi * MULT_REPS + ri)
            pl_m = result_m.planted
            mult_cvdrop.append((pl_m.cv0_pool_m_s - pl_m.cv_end_pool_m_s) / pl_m.cv0_pool_m_s)
            mult_slope.append(res_m.mnf_slope_hz_per_s)
            mult_fi.append(res_m.raw_fatigue_index_per_s)
    mult_cvdrop = np.array(mult_cvdrop).reshape(len(LAMBDA_MULTS), MULT_REPS)
    mult_slope = np.array(mult_slope).reshape(len(LAMBDA_MULTS), MULT_REPS)
    cvdrop_med = np.median(mult_cvdrop, axis=1)
    slope_med = np.median(mult_slope, axis=1)
    rho_cv = metrics.spearman_rho(np.repeat(LAMBDA_MULTS, MULT_REPS), mult_cvdrop.ravel())
    rho_slope = metrics.spearman_rho(np.repeat(LAMBDA_MULTS, MULT_REPS), mult_slope.ravel())
    mult_ok = (bool(np.all(np.diff(cvdrop_med) > 0.0)) and bool(np.all(np.diff(slope_med) < 0.0))
               and rho_cv >= MULT_RHO_MIN and rho_slope <= -MULT_RHO_MIN)
    rep.check("F03", "planted CV drop vs measured MNF slope move together",
              mult_ok,
              f"CV drop {', '.join(f'{v:.3f}' for v in cvdrop_med)} vs MNF slope "
              f"{', '.join(f'{s:+.3f}' for s in slope_med)} Hz/s at x"
              f"{'/'.join(f'{m:g}' for m in LAMBDA_MULTS)}; rho(CV) {rho_cv:.3f}, "
              f"rho(slope) {rho_slope:.3f}")
    rep.metric("mult_rho_cvdrop", rho_cv)
    rep.metric("mult_rho_mnfslope", rho_slope)
    figures["dose_response"] = (DOSE_PCTS, dose_med, dose_planted, LAMBDA_MULTS,
                                cvdrop_med, slope_med)

    subjects_a = make_subjects(N_COHORT, SEED_COHORT_A)
    raw_a, planted_a = [], []
    for i, subj_a in enumerate(subjects_a):
        result_a, res_a = simulate(subj_a, seed=13101 + i)
        if res_a.has_verdict:
            raw_a.append(res_a.raw_fatigue_index_per_s)
            planted_a.append(result_a.planted.fatigue_index_per_s)
    calibration = analyze.FatigueCalibration.fit(np.array(raw_a), np.array(planted_a))
    fit_rel = np.array([relative_error(calibration.estimate(r), p)
                        for r, p in zip(raw_a, planted_a)])
    rep.check("F04", "calibration fit describes its own cohort (A)",
              len(raw_a) >= N_COHORT - 2 and float(np.max(np.abs(fit_rel))) <= 3.0 * CAL_SD_LIMIT,
              f"{len(raw_a)}/{N_COHORT} verdicts; slope {calibration.slope:.4f}, intercept "
              f"{calibration.intercept:+.6f} /s; worst |rel err| {np.max(np.abs(fit_rel)):.1%}")
    rep.metric("cal_slope", calibration.slope)
    rep.metric("cal_intercept_per_s", calibration.intercept)

    subjects_b = make_subjects(N_COHORT, SEED_COHORT_B)
    raw_b, planted_b, rel_b, res_b_list = [], [], [], []
    for i, subj_b in enumerate(subjects_b):
        result_b, res_b = simulate(subj_b, seed=13102 + i)
        res_b_list.append(res_b)
        if res_b.has_verdict:
            raw_b.append(res_b.raw_fatigue_index_per_s)
            planted_b.append(result_b.planted.fatigue_index_per_s)
            rel_b.append(relative_error(calibration.estimate(res_b.raw_fatigue_index_per_s),
                                        result_b.planted.fatigue_index_per_s))
    raw_b, planted_b, rel_b = np.array(raw_b), np.array(planted_b), np.array(rel_b)
    n_verdicts = len(rel_b)
    mean_rel, sd_rel = metrics.mean_finite(rel_b), metrics.sd_finite(rel_b)
    _, p_overall = metrics.one_sample_t(rel_b)
    worst_band = 0.0
    bands = error_bands(rel_b, planted_b, 3)
    for lo, hi, bmean, _bsd, _n in bands:
        worst_band = max(worst_band, abs(bmean))
    alpha_bonf = bonferroni_alpha(0.05, 4)
    rep.check("F05", "held-out cohort B: |mean| <= 0.08, SD <= 0.20 relative error",
              abs(mean_rel) <= CAL_MEAN_LIMIT and sd_rel <= CAL_SD_LIMIT,
              f"{n_verdicts}/{N_COHORT} verdicts; mean {mean_rel:+.4f}, SD {sd_rel:.4f} relative")
    rep.check("F06", "no dose band biased beyond 0.15 relative (3 bands)",
              worst_band <= CAL_BAND_LIMIT,
              f"worst band |mean| {worst_band:.4f} (limit {CAL_BAND_LIMIT}); min p "
              f"{p_overall:.3f} vs Bonferroni alpha {alpha_bonf:.4f} (0.05/4)")
    rep.metric("cohortB_mean_rel_err", mean_rel)
    rep.metric("cohortB_sd_rel_err", sd_rel)
    rep.metric("cohortB_t_pvalue", p_overall)
    for lo, hi, bmean, bsd, n in bands:
        rep.metric(f"cohortB_band_{lo:.4f}_{hi:.4f}_mean", bmean)
    rep.info("raw (uncalibrated) index on cohort B: mean "
             f"{np.mean([relative_error(r, p) for r, p in zip(raw_b, planted_b)]):+.4f} relative - "
             "the calibration removes the estimator's systematic over-read")
    figures["cohort_validation"] = (planted_b, rel_b, mean_rel, sd_rel, bands)

    rms_pos = [r.rms_slope_per_s for r in res_b_list if r.has_verdict]
    rms_pos_share = float(np.mean(np.array(rms_pos) > 0.0))
    rep.check("F07", "amplitude marker: RMS rises with fatigue on cohort B",
              float(np.median(rms_pos)) > 0.0 and rms_pos_share >= 0.8,
              f"ln(RMS) slope median {np.median(rms_pos):+.5f} /s, positive for "
              f"{rms_pos_share:.0%} of {len(rms_pos)} verdicts (MUAPs broaden as CV falls)")
    rep.metric("cohortB_rms_slope_median", float(np.median(rms_pos)))

    subj_r = sample_subject(np.random.default_rng(SEED_REPEAT), pct_mvc=50.0)
    retest_fi = []
    for i in range(RETEST_REPEATS):
        result_r, res_r = simulate(subj_r, seed=SEED_REPEAT + i)
        retest_fi.append(res_r.raw_fatigue_index_per_s)
    retest_fi = np.array(retest_fi)
    retest_cv = float(np.std(retest_fi, ddof=1) / np.mean(retest_fi))
    rep.check("F08", f"test-retest over {RETEST_REPEATS} seeds: CV of the index",
              retest_cv <= RETEST_CV_LIMIT,
              f"index {np.mean(retest_fi):.5f} +/- {np.std(retest_fi, ddof=1):.5f} /s "
              f"(CV {retest_cv:.1%}, limit {RETEST_CV_LIMIT:.0%}), same fixed subject pool")
    rep.metric("retest_cv", retest_cv)

    design_seeds = set(range(SEED_DESIGN_START, SEED_DESIGN_STOP))
    report_seeds = [SEED_COHORT_A, SEED_COHORT_B, SEED_REPEAT, SEED_MODEL, SEED_DOSE,
                    SEED_EDGE, SEED_MULTIPLIER]
    rep.check("F09", "reported seeds never used for tuning",
              all(seed not in design_seeds for seed in report_seeds),
              f"all report seeds outside the design block {SEED_DESIGN_START}-"
              f"{SEED_DESIGN_STOP - 1}")

    # ================================================================== 4 edge cases
    rep.section("Edge cases and conditions (each: detectable condition + status flag)")
    clean_fi = res_ref.raw_fatigue_index_per_s
    edge = {}
    for i, (name, fault_kw, cfg_kw) in enumerate(EDGE_CASES):
        subj_e = sample_subject(np.random.default_rng(SEED_MODEL), pct_mvc=60.0)
        result_e, res_e = simulate(subj_e, seed=SEED_EDGE + i,
                                   faults=Faults(**fault_kw),
                                   config=SimConfig(**cfg_kw) if cfg_kw else None)
        edge[name] = (result_e, res_e)

    def edge_rel(name):
        result_e, res_e = edge[name]
        return relative_error(res_e.raw_fatigue_index_per_s, clean_fi)

    for name, check_id in (("powerline_50", "E01"), ("powerline_60", "E02")):
        _result_e, res_e = edge[name]
        rel = edge_rel(name)
        rep.check(check_id, f"mains {name.split('_')[1]} Hz: POWERLINE flag, reading kept",
                  bool(res_e.status & Status.POWERLINE) and res_e.has_verdict
                  and abs(rel) <= EDGE_FI_LIMIT,
                  f"status {res_e.status.name}; index shift vs clean run {rel:+.1%} "
                  f"(limit {EDGE_FI_LIMIT:.0%}) - the notches protect the estimate")
        rep.metric(f"edge_{name}_rel", rel)
    res_e = edge["motion_moderate"][1]
    rel = edge_rel("motion_moderate")
    rep.check("E03", "moderate motion (2 taps): ARTEFACT flag, reading kept",
              bool(res_e.status & Status.ARTEFACT) and res_e.has_verdict
              and abs(rel) <= EDGE_FI_LIMIT,
              f"status {res_e.status.name}; {res_e.excluded_fraction:.1%} of samples masked; "
              f"index shift {rel:+.1%} (limit {EDGE_FI_LIMIT:.0%})")
    rep.metric("edge_motion_moderate_rel", rel)
    res_e = edge["motion_severe"][1]
    rep.check("E04", "severe motion (14 taps): reading withheld, ARTEFACT flag",
              bool(res_e.status & Status.ARTEFACT) and not res_e.has_verdict,
              f"status {res_e.status.name}; {res_e.excluded_fraction:.1%} masked "
              f"(withhold above 30%), no reading shown")
    res_e = edge["ecg_crosstalk"][1]
    rel = edge_rel("ecg_crosstalk")
    rep.check("E05", "ECG crosstalk (2 mV QRS): flagged, reading kept",
              bool(res_e.status & Status.ECG_CROSSTALK) and res_e.has_verdict
              and abs(rel) <= EDGE_FI_LIMIT,
              f"status {res_e.status.name}; index shift {rel:+.1%} (limit {EDGE_FI_LIMIT:.0%}); "
              f"QRS trains do not mask as motion")
    rep.metric("edge_ecg_rel", rel)
    res_e = edge["detach_1"][1]
    rel = edge_rel("detach_1")
    rep.check("E06", "one detached electrode: DETACHMENT flag, channel excluded",
              bool(res_e.status & Status.DETACHMENT)
              and not bool(res_e.status & Status.CHANNEL_DROPOUT)
              and res_e.n_usable_channels == 5 and res_e.has_verdict
              and abs(rel) <= EDGE_FI_LIMIT,
              f"status {res_e.status.name}; {res_e.n_usable_channels}/6 channels usable; "
              f"index shift {rel:+.1%} (limit {EDGE_FI_LIMIT:.0%})")
    rep.metric("edge_detach_rel", rel)
    res_e = edge["dropout_2"][1]
    rel = edge_rel("dropout_2")
    rep.check("E07", "two dropped-out electrodes: DROPOUT flag, reading kept",
              bool(res_e.status & Status.CHANNEL_DROPOUT) and res_e.n_usable_channels == 4
              and res_e.has_verdict and abs(rel) <= EDGE_FI_LIMIT_DROPOUT,
              f"status {res_e.status.name}; {res_e.n_usable_channels}/6 usable; index shift "
              f"{rel:+.1%} (limit {EDGE_FI_LIMIT_DROPOUT:.0%})")
    rep.metric("edge_dropout_rel", rel)
    res_e = edge["low_snr_flag"][1]
    rel = edge_rel("low_snr_flag")
    rep.check("E08", "8x sensor noise: LOW_SNR flag, reading kept",
              bool(res_e.status & Status.LOW_SNR) and res_e.has_verdict
              and abs(rel) <= EDGE_FI_LIMIT,
              f"status {res_e.status.name}; SNR {res_e.snr_db:.1f} dB (flag < 22); index shift "
              f"{rel:+.1%}")
    rep.metric("edge_lowsnr_flag_rel", rel)
    res_e = edge["low_snr_severe"][1]
    rep.check("E09", "35x sensor noise: LOW_SNR, reading withheld",
              bool(res_e.status & Status.LOW_SNR) and not res_e.has_verdict,
              f"status {res_e.status.name}; SNR {res_e.snr_db:.1f} dB (withhold < 12), "
              f"no reading shown")
    res_e = edge["exhaustion"][1]
    rep.check("E10", "task exhaustion at 20 s: TASK_EXHAUSTED, reading withheld",
              bool(res_e.status & Status.TASK_EXHAUSTED) and not res_e.has_verdict,
              f"status {res_e.status.name}; force sags below 85% of target, no reading shown")
    res_e = edge["too_short"][1]
    rep.check("E11", "6 s recording (minimum 8 s): TOO_SHORT, reading withheld",
              bool(res_e.status & Status.TOO_SHORT) and not res_e.has_verdict,
              f"status {res_e.status.name}; no spectral trend is estimable, no reading shown")
    result_h, res_h = edge["too_short"]
    result_a = synth.run_contraction(subject60, seed=SEED_EDGE + 11)
    result_b0 = synth.run_contraction(replace(subject60, lambda_subj_per_s=0.0), seed=SEED_EDGE + 12)
    spliced = Recording(
        data_uv=np.concatenate([result_a.recording.data_uv[:3], result_b0.recording.data_uv[3:]]),
        force_frac=result_a.recording.force_frac, target_frac=result_a.recording.target_frac,
        fs_hz=result_a.recording.fs_hz, duration_s=result_a.recording.duration_s,
        channel_offsets_mm=result_a.recording.channel_offsets_mm)
    res_splice = analyze_fatigue(spliced)
    rep.check("E12", "channels disagree (half-fatigued array): LOW_AGREEMENT, withheld",
              bool(res_splice.status & Status.LOW_AGREEMENT) and not res_splice.has_verdict,
              f"status {res_splice.status.name}; agreement {res_splice.agreement_frac:.0%} "
              f"(require >= 60%), no reading shown")

    # ================================================================== 5 configuration validation
    rep.section("Configuration validation")
    subject_v = sample_subject(np.random.default_rng(SEED_MODEL), pct_mvc=60.0)
    invalid_cases = [
        lambda: SimConfig(fs_hz=100.0),
        lambda: SimConfig(duration_s=1000.0),
        lambda: SimConfig(n_channels=1),
        lambda: SimConfig(ied_mm=0.0),
        lambda: SimConfig(noise_sd_uv=0.0),
        lambda: SpectralConfig(window_s=10.0),
        lambda: SpectralConfig(hop_s=0.6, window_s=0.5),
        lambda: SpectralConfig(nfft=100),
        lambda: SpectralConfig(band_hz=(400.0, 20.0)),
        lambda: analyze.AnalysisConfig(fs_hz=600.0),
        lambda: analyze.AnalysisConfig(artefact_flag_frac=0.5, artefact_max_frac=0.2),
        lambda: analyze.AnalysisConfig(snr_flag_db=5.0, snr_min_db=10.0),
        lambda: analyze.AnalysisConfig(powerline_ratio=1.0),
        lambda: physiology.validate_subject(replace(subject_v, pct_mvc=2.0)),
        lambda: physiology.validate_subject(replace(subject_v, cv0_m_s=subject_v.cv0_m_s * 10.0)),
        lambda: Faults(line_freq_hz=55.0, line_amp_uv=100.0),
        lambda: Faults(line_amp_uv=100.0),
        lambda: Faults(motion_taps_s=(5.0,), motion_amp_uv=0.0),
        lambda: Faults(ecg_bpm=400.0),
        lambda: Faults(noise_scale=0.0),
        lambda: Faults(detach_channels=(1,), dropout_channels=(1,)),
        lambda: analyze.FatigueCalibration(-1.0, 0.0),
        lambda: analyze.FatigueCalibration(float("nan"), 0.0),
        lambda: spectral_moments(np.zeros(10), np.arange(10) * 50.0, (20.0, 400.0)),
        lambda: theil_sen_slope(np.ones(5), np.arange(5.0)),
        lambda: metrics.bonferroni_alpha(0.05, 0),
        lambda: filters.design_hp(30.0),
        lambda: metrics.linear_fit(np.ones(5), np.arange(5.0)),
    ]
    invalid = sum(1 for case in invalid_cases if _raises_value_error(case))
    rep.check("V01", "invalid configurations and parameters rejected", invalid == len(invalid_cases),
              f"{invalid}/{len(invalid_cases)} raised ValueError")

    # ================================================================== summary
    passed = sum(ok for _, ok in rep.results)
    print(f"\n{passed}/{len(rep.results)} checks passed")
    if make_plots:
        make_all_figures(IMG_DIR, figures, edge, clean_fi)
        print("figures written to docs/img/")
    return rep.results


def make_all_figures(img_dir: Path, figures: dict, edge: dict, clean_fi: float):
    """Render the validation figures into docs/img/."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    img_dir.mkdir(parents=True, exist_ok=True)

    # --- spectral tracking: spectrogram + MNF/MDF trajectories with Theil-Sen fits
    recording, spec_cfg = figures["spectral_tracking"]
    times, freqs, psd = stft_psd(recording.data_uv[0], FS_HZ, spec_cfg)
    times_m, mnf, mdf = window_mnf_mdf(recording.data_uv[0], FS_HZ, spec_cfg)
    slope_mnf, intercept_mnf = theil_sen_slope(times_m, mnf)
    slope_mdf, intercept_mdf = theil_sen_slope(times_m, mdf)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7), sharex=True,
                                   constrained_layout=True)
    psd_db = 10.0 * np.log10(np.maximum(psd, np.max(psd) * 1e-9))
    ax1.pcolormesh(times, freqs, psd_db, shading="auto", cmap="magma",
                   vmin=psd_db.max() - 60.0)
    ax1.set_ylabel("frequency (Hz)")
    ax1.set_ylim(0, 450)
    ax1.set_title("Channel 0 STFT power spectrum over the sustained contraction")
    ax2.plot(times_m, mnf, ".", color="#1f77b4", label="MNF per window")
    ax2.plot(times_m, mdf, ".", color="#ff7f0e", label="MDF per window")
    ax2.plot(times_m, intercept_mnf + slope_mnf * times_m, "-", color="#1f77b4",
             label=f"MNF Theil-Sen {slope_mnf:+.3f} Hz/s")
    ax2.plot(times_m, intercept_mdf + slope_mdf * times_m, "-", color="#ff7f0e",
             label=f"MDF Theil-Sen {slope_mdf:+.3f} Hz/s")
    ax2.set_xlabel("time (s)")
    ax2.set_ylabel("frequency (Hz)")
    ax2.legend(fontsize=8, loc="upper right")
    ax2.set_title("Spectral moments drift down as conduction velocity falls")
    fig.savefig(img_dir / "spectral_tracking.png", dpi=140)
    plt.close(fig)

    # --- dose-response + multiplier sweep
    pcts, dose_med, dose_planted, mults, cvdrop_med, slope_med = figures["dose_response"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2), constrained_layout=True)
    ax1.plot(pcts, [LAMBDA_REF_40_PER_S * (p / 40.0) ** FATIGUE_BETA for p in pcts],
             "k--", label="planted dose law (pool level)")
    ax1.plot(pcts, dose_med, "o-", color="#d62728", label="measured index (median)")
    ax1.set_xlabel("sustained target (%MVC)")
    ax1.set_ylabel("fatigue index (1/s)")
    ax1.set_title("Dose-response: higher force, faster spectral drift")
    ax1.legend(fontsize=8)
    ax2.plot(cvdrop_med, np.abs(slope_med), "o", color="#2ca02c")
    for m, cv, sl in zip(mults, cvdrop_med, slope_med):
        ax2.annotate(f"x{m:g}", (cv, abs(sl)), textcoords="offset points", xytext=(6, 3),
                     fontsize=8)
    ax2.set_xlabel("planted pool conduction-velocity drop over the contraction")
    ax2.set_ylabel("|MNF slope| (Hz/s)")
    ax2.set_title("Mechanism check: CV drop drives the measured slope")
    fig.savefig(img_dir / "dose_response.png", dpi=140)
    plt.close(fig)

    # --- held-out cohort validation
    planted_b, rel_b, mean_rel, sd_rel, bands = figures["cohort_validation"]
    fig, ax = plt.subplots(figsize=(8.5, 4.6), constrained_layout=True)
    ax.plot(planted_b, rel_b, ".", color="#1f77b4", alpha=0.8)
    ax.axhline(mean_rel, color="#d62728", label=f"mean {mean_rel:+.4f}")
    ax.axhspan(mean_rel - 1.96 * sd_rel, mean_rel + 1.96 * sd_rel, color="#d62728", alpha=0.15,
               label=f"+/- 1.96 SD ({sd_rel:.4f})")
    band_x = [(lo + hi) / 2 for lo, hi, *_ in bands]
    band_y = [b[2] for b in bands]
    ax.plot(band_x, band_y, "s", color="#7f7f7f", label="dose-band means")
    ax.set_xlabel("planted fatigue index (1/s)")
    ax.set_ylabel("relative error of the calibrated index")
    ax.set_title("Held-out cohort B: calibrated fatigue-rate error vs planted truth")
    ax.legend(fontsize=8)
    fig.savefig(img_dir / "cohort_validation.png", dpi=140)
    plt.close(fig)

    # --- edge-case gallery: raw channel 0 around the disturbance
    gallery = [
        ("powerline_50", "50 Hz mains (flag POWERLINE, reading kept)", 0.0, 2.0),
        ("motion_moderate", "2 tap bursts 600 uV (ARTEFACT, kept)", 8.5, 13.5),
        ("ecg_crosstalk", "2 mV ECG crosstalk (ECG_CROSSTALK, kept)", 4.0, 9.0),
        ("detach_1", "electrode 3 detached (DETACHMENT, channel out)", 0.0, 36.0),
        ("dropout_2", "electrodes 2+5 dropped out (DROPOUT, kept)", 0.0, 4.0),
        ("low_snr_severe", "35x sensor noise (LOW_SNR, withheld)", 10.0, 14.0),
    ]
    fig, axes = plt.subplots(3, 2, figsize=(11, 8), constrained_layout=True)
    for ax, (name, title, t0, t1) in zip(axes.ravel(), gallery):
        result_e, res_e = edge[name]
        data = result_e.recording.data_uv[0]
        i0, i1 = int(t0 * FS_HZ), min(int(t1 * FS_HZ), data.size)
        tt = np.arange(i0, i1) / FS_HZ
        ax.plot(tt, data[i0:i1], lw=0.6, color="#1f77b4")
        ax.set_title(f"{title}\nstatus {res_e.status.name}", fontsize=9)
        ax.set_ylabel("uV")
    for ax in axes[-1]:
        ax.set_xlabel("time (s)")
    fig.suptitle("Edge cases: every condition ends in a flag, the verdict is withheld when "
                 "the signal cannot support one")
    fig.savefig(img_dir / "edge_cases.png", dpi=140)
    plt.close(fig)


def _raises_value_error(case) -> bool:
    try:
        case()
    except ValueError:
        return True
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-plot", action="store_true", help="skip the figures")
    args = parser.parse_args(argv)
    results = run_checks(make_plots=not args.no_plot)
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
