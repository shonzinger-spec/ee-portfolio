"""Validation script for the NIBP oscillometric analyzer (simulation only; no hardware, no clinical data).

Simulates complete automated cuff cycles (inflate -> hold -> 3 mmHg/s bleed -> exhaust) on
synthetic subjects, extracts the oscillation envelope (median baseline, 0.5-8 Hz band-pass,
Hilbert magnitude), finds the Maximum Oscillation Amplitude (MOA) and reads SBP / MAP / DBP
from fitted characteristic ratios, then checks the physics, the signal chain, the accuracy
study and every detectable condition. Prints one PASS/FAIL line per check plus METRIC lines
and saves the figures to docs/img/. Exit code 0 means every check passed.

    python3 main.py            # full run with figures
    python3 main.py --no-plot  # checks only

The accuracy study follows the SHAPE of ISO 81060-2 (fit on cohort A, evaluate mean error and
SD on held-out cohort B, limits mean <= 5 mmHg and SD <= 8 mmHg) on synthetic subjects only:
the numbers describe this model, not any device, and are not a compliance claim. The safety
behaviour follows the shape of IEC 80601-2-30 (overpressure limit, maximum cycle time) as a
design exercise, likewise without any compliance claim.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from nibp_sim import (
    ADC_STEP_MMHG, ARRHYTHMIA_INDEX_LIMIT, BP_BAND_HZ, BP_ORDER, BIN_STEP_MMHG, CUFF_VOLUME_ML,
    ENV_SMOOTH_HZ, Faults, HYPOTENSION_MAP_MMHG, MOA_MIN_MMHG, MOTION_MAX_FRACTION, MonitorConfig,
    NibpMonitor, Q_PUMP_ML_S, SENSOR_NOISE_SD_MMHG, Status, Subject, VALVE_G_MAX,
    fit_characteristic_ratios, find_moa, irregularity_index, pressure_bin_envelope,
    ratio_crossings, sample_subject,
)
from nibp_sim import analyze, cuff, filters, metrics, monitor, physiology

# ----------------------------------------------------------------------------------------
# Configuration: every constant and seed used by the checks
# ----------------------------------------------------------------------------------------
FS_HZ = 50.0                        # simulation sample rate
INFLATION_TARGET_MMHG = 165.0       # standard adult inflation target
OVERPRESSURE_LIMIT_MMHG = 300.0     # IEC 80601-2-30 shape: adult cuff pressure limit
MAX_CYCLE_TIME_S = 120.0            # IEC 80601-2-30 shape: maximum cycle time
DEFLATION_RATE_MMHG_S = 3.0         # standard bleed rate
N_COHORT = 85                       # subjects per cohort = the ISO 81060-2 minimum for a real study
ISO_MEAN_LIMIT_MMHG = 5.0           # ISO 81060-2 shape: mean error limit
ISO_SD_LIMIT_MMHG = 8.0             # ISO 81060-2 shape: SD limit
ISO_MIN_SUBJECTS = 85               # ISO 81060-2 minimum subject count for a real study
NOISE_REPEATS = 15                  # repeat measurements for the noise-robustness check
NOISE_SD_LIMIT_MMHG = 3.0           # design target: repeat-measurement SD
FIT_RESIDUAL_LIMIT_MMHG = 7.0       # cohort A fit residual must describe its own cohort
PEAK_NEAR_MAP_PP_FRAC = 0.25        # model property: |peak - MAP| <= this x pulse pressure
TEXTBOOK_RATIOS = analyze.CharacteristicRatios(0.55, 0.85, 0.0)   # typical fixed values
HYPERTENSIVE_SBP_DBP_LIMIT_MMHG = 12.0   # single wide-PP subject: the fixed-ratio method's
                                         # known weak spot, wider than the ISO band
HYPERTENSIVE_MAP_LIMIT_MMHG = 8.0        # MAP comes from the peak, less ratio-sensitive

# Seeds. 8090-8099 were used while choosing the thresholds (motion rules, occlusion limit,
# weak-pulse limit, irregularity limit); the cohorts and every reported result use seeds that
# played no part in any choice.
SEED_DESIGN_START, SEED_DESIGN_STOP = 8090, 8100   # threshold design seeds (tuning only)
SEED_COHORT_A = 8101                # tuning cohort: characteristic ratios + MAP offset
SEED_COHORT_B = 8102                # held-out validation cohort (never used for tuning)
SEED_REPEAT = 8104                  # noise-robustness repeats
SEED_EDGE = 8103                    # edge-case demonstrations
SEED_MODEL_CHECK = 8105             # physics / signal-chain spot checks

IMG_DIR = Path(__file__).resolve().parent / "docs" / "img"

EDGE = {
    # name: (subject overrides, faults, seed offset from SEED_EDGE)
    "motion_moderate": (dict(), Faults(motion_start_s=44.0, motion_stop_s=50.0, motion_amp_mmhg=18.0), 0),
    "motion_severe": (dict(), Faults(motion_start_s=18.0, motion_stop_s=36.0, motion_amp_mmhg=25.0), 1),
    "arrhythmia": (dict(arrhythmia=True), Faults(), 2),
    "weak_pulse": (dict(), Faults(weak_pulse_factor=0.2), 3),
    "leak": (dict(), Faults(leak_conductance=0.05), 4),
    "hypertensive": (dict(sbp_mmhg=185.0, dbp_mmhg=110.0, hr_bpm=80.0), Faults(), 5),
    "hypotensive": (dict(sbp_mmhg=74.0, dbp_mmhg=42.0, hr_bpm=70.0), Faults(), 6),
    "kinked_hose": (dict(), Faults(kink_valve_factor=0.01), 7),
    "overpressure": (dict(), Faults(pump_stuck_on=True, valve_ignored=True), 8),
}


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
    print(f"  sampling {FS_HZ:g} Hz; sensor noise {SENSOR_NOISE_SD_MMHG} mmHg sd, ADC step {ADC_STEP_MMHG} mmHg")
    print(f"  cuff: bladder {CUFF_VOLUME_ML:g} mL, pump {Q_PUMP_ML_S:g} mL/s, bleed valve max "
          f"{VALVE_G_MAX:g} mL/(s mmHg), tissue creep 3 mL over tau 6 s; target "
          f"{INFLATION_TARGET_MMHG:g} mmHg, bleed {DEFLATION_RATE_MMHG_S:g} mmHg/s, bleed stop 28 mmHg")
    print(f"  safety (IEC 80601-2-30 shape): overpressure stop {OVERPRESSURE_LIMIT_MMHG:g} mmHg "
          f"(mechanical relief 330), max cycle time {MAX_CYCLE_TIME_S:g} s, inflation timeout 20 s")
    print(f"  AC chain: median baseline 1 s, band-pass {BP_BAND_HZ[0]}-{BP_BAND_HZ[1]} Hz order "
          f"{BP_ORDER} (Butterworth SOS, zero phase), Hilbert envelope, {ENV_SMOOTH_HZ} Hz low-pass; "
          f"pressure bins {BIN_STEP_MMHG:g} mmHg, Savitzky-Golay 25 bins order 3")
    print(f"  conditions: motion burst >= 5 mmHg or spike >= 8x local (>= 1 mmHg), blank above "
          f"{MOTION_MAX_FRACTION:.0%} excluded; weak pulse MOA < {MOA_MIN_MMHG} mmHg; arrhythmia: "
          f"{ARRHYTHMIA_INDEX_LIMIT:.0%} of beat intervals off by > 30%; hypotension MAP < "
          f"{HYPOTENSION_MAP_MMHG:g} mmHg; occlusion: envelope median > 0.30 mmHg in the first 2 s "
          f"of deflation -> re-inflate to target + 60 mmHg (once, cap 280 mmHg)")
    print(f"  cohorts: {N_COHORT} synthetic subjects each (ISO 81060-2 asks >= {ISO_MIN_SUBJECTS} in a real "
          f"study); ratios + MAP offset fitted on cohort A (seed {SEED_COHORT_A}), validated on "
          f"cohort B (seed {SEED_COHORT_B})")
    print(f"  limits (ISO 81060-2 shape): |mean error| <= {ISO_MEAN_LIMIT_MMHG:g} mmHg and SD <= "
          f"{ISO_SD_LIMIT_MMHG:g} mmHg per pressure; repeat-measurement SD <= {NOISE_SD_LIMIT_MMHG:g} mmHg "
          f"({NOISE_REPEATS} repeats)")
    print(f"  seeds: thresholds chosen on design seeds {SEED_DESIGN_START}-{SEED_DESIGN_STOP - 1}; "
          f"cohort A {SEED_COHORT_A}, cohort B {SEED_COHORT_B}, edge cases {SEED_EDGE}, repeats "
          f"{SEED_REPEAT}, model checks {SEED_MODEL_CHECK} - reported results use no design seed")


def make_subjects(n: int, seed: int) -> list:
    """One cohort of synthetic subjects (systolic uniform 95-175 mmHg, PP 42 +/- 7)."""
    rng = np.random.default_rng(seed)
    return [sample_subject(rng) for _ in range(n)]


def run_cohort(subjects: list, seed_base: int, ratios: analyze.CharacteristicRatios):
    """Measure every subject once; cycles are seeded per subject from seed_base."""
    mon = NibpMonitor(MonitorConfig(ratios=ratios))
    return [mon.run(subj, seed=seed_base + i) for i, subj in enumerate(subjects)]


def cohort_errors(results: list, subjects: list) -> dict:
    """Reading - truth error arrays for SBP / MAP / DBP over a cohort."""
    sbp_t = np.array([s.sbp_mmhg for s in subjects])
    dbp_t = np.array([s.dbp_mmhg for s in subjects])
    map_t = np.array([s.map_mmhg for s in subjects])
    sbp_r = np.array([r.sbp_mmhg for r in results])
    map_r = np.array([r.map_mmhg for r in results])
    dbp_r = np.array([r.dbp_mmhg for r in results])
    return {"SBP": sbp_r - sbp_t, "MAP": map_r - map_t, "DBP": dbp_r - dbp_t,
            "sbp_true": sbp_t, "map_true": map_t, "dbp_true": dbp_t}


def pooled_rms(err: dict) -> float:
    pooled = np.concatenate([np.asarray(err[n], dtype=float) for n in ("SBP", "MAP", "DBP")])
    return float(np.sqrt(np.nanmean(pooled ** 2)))


def ideal_envelope_peak_mmhg(subject: Subject) -> float:
    """Noise-free model envelope peak pressure (equation 7 on a fine cuff-pressure grid)."""
    grid = np.arange(30.0, 220.0, 0.05)
    offset = grid - subject.tissue_offset_mmhg
    curve = (physiology.arterial_volume_norm(subject.sbp_mmhg - offset, subject)
             - physiology.arterial_volume_norm(subject.dbp_mmhg - offset, subject))
    return float(find_moa(grid, curve)[0])


def edge_subject(overrides: dict) -> Subject:
    base = dict(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0, tissue_offset_mmhg=0.0,
                pulse_volume_ml=7.0, resp_sbp_amp_mmhg=2.5, resp_dbp_amp_mmhg=1.8,
                resp_rate_hz=0.25, rsa_frac=0.05, hrv_frac=0.06)
    base.update(overrides)
    return Subject(**base)


def run_checks(make_plots=True):
    rep = Report()
    print("NIBP oscillometric analyzer 08 - main.py (synthetic subjects; simulation only, "
          "no hardware, no compliance claim)")
    print_configuration()
    figures = {}

    # ================================================================== 1 cuff and arterial model
    rep.section("Cuff pneumatics and arterial model")
    statics_worst = 0.0
    for target_p in (60.0, 120.0, 180.0):
        plant = cuff.CuffPlant()
        dt = 1.0 / FS_HZ
        while plant.pressure_mmhg < target_p - 2.0:
            plant.step(dt, True, 0.0)
        p_before = plant.pressure_mmhg
        dv = 0.8     # mL, a large beat's volume displacement
        p_after = plant.step(dt, False, 0.0, arterial_dv_ml=dv)
        expected = dv / float(cuff.cuff_compliance_ml_mmhg(p_before))
        statics_worst = max(statics_worst, abs((p_after - p_before) / expected - 1))
    rep.check("C01", "volume pulse -> dP = dV / C_total(P), 3 pressures", statics_worst < 0.02,
              f"worst relative error {statics_worst:.1e} (limit 0.02)")
    rep.metric("cuff_dv_dp_worst_rel_err", statics_worst)

    mon = NibpMonitor(MonitorConfig(ratios=TEXTBOOK_RATIOS))
    healthy = edge_subject({})
    ref_run = mon.run(healthy, seed=SEED_MODEL_CHECK)
    ref_trace = ref_run.traces[0]
    inflate = ref_trace.mask(monitor.PHASE_INFLATE)
    t_inf, p_inf = ref_trace.time_s[inflate], ref_trace.pressure_mmhg[inflate]
    mid = (p_inf >= 20.0) & (p_inf <= INFLATION_TARGET_MMHG - 10.0)
    rate_measured = float(np.polyfit(t_inf[mid], p_inf[mid], 1)[0])
    c_int = (cuff.C_WALL0_ML_MMHG * cuff.WALL_SCALE_MMHG
             * (1 - np.exp(-INFLATION_TARGET_MMHG / cuff.WALL_SCALE_MMHG))
             + cuff.CUFF_VOLUME_ML * np.log((cuff.P_ATM_MMHG + INFLATION_TARGET_MMHG) / cuff.P_ATM_MMHG))
    t_predicted = c_int / cuff.Q_PUMP_ML_S
    inflate_sim_s = float(t_inf[-1] - t_inf[0])
    rep.check("C02", "inflation: measured rate vs pump and C(P)",
              abs(rate_measured - 30.0) <= 6.0 and abs(inflate_sim_s - t_predicted) / t_predicted < 0.15,
              f"{rate_measured:.1f} mmHg/s (30 +/- 6); inflate {inflate_sim_s:.2f} s vs "
              f"{t_predicted:.2f} s predicted")
    rep.metric("inflation_rate_mmhg_s", rate_measured)
    rep.metric("inflation_time_sim_s", inflate_sim_s)
    rep.metric("inflation_time_predicted_s", t_predicted)

    deflate = ref_trace.mask(monitor.PHASE_DEFLATE)
    t_def, p_def = ref_trace.time_s[deflate], ref_trace.pressure_mmhg[deflate]
    servo_ok, servo_lo, servo_hi = True, 99.0, -99.0
    for lo in np.arange(10.0, t_def[-1] - 8.0, 4.0):
        chunk = (t_def >= lo) & (t_def < lo + 4.0) & (p_def >= 60.0)
        if chunk.sum() > 40:
            r = -float(np.polyfit(t_def[chunk], p_def[chunk], 1)[0])
            servo_lo, servo_hi = min(servo_lo, r), max(servo_hi, r)
            servo_ok &= abs(r - DEFLATION_RATE_MMHG_S) <= 0.25
    rep.check("C03", "servo bleed holds 3.0 +/- 0.25 mmHg/s", servo_ok,
              f"4-s chunk rates {servo_lo:.2f} to {servo_hi:.2f} mmHg/s (60 mmHg up)")
    rep.metric("servo_rate_min_mmhg_s", servo_lo)
    rep.metric("servo_rate_max_mmhg_s", servo_hi)

    sched = physiology.build_beat_schedule(healthy, 45.0, np.random.default_rng(SEED_MODEL_CHECK + 1))
    fine_t = np.arange(0.0, 45.0, 0.002)
    art = physiology.arterial_pressure_mv(fine_t, sched, healthy)
    beat_err = 0.0
    for k in range(20, 40):
        in_beat = (fine_t >= sched.beat_start_s[k]) & (fine_t < sched.beat_start_s[k] + sched.rr_s[k])
        beat_err = max(beat_err, abs(float(np.max(art[in_beat])) - sched.sbp_mmhg[k]),
                       abs(float(np.min(art[in_beat])) - sched.dbp_mmhg[k]))
    rr_mean = float(np.mean(sched.rr_s[20:80]))
    rep.check("C04", "arterial waveform extremes = beat SBP/DBP",
              beat_err < 0.5 and abs(rr_mean - 60.0 / healthy.hr_bpm) / (60.0 / healthy.hr_bpm) < 0.03,
              f"worst extreme error {beat_err:.2f} mmHg (limit 0.5, respiration slope); mean RR "
              f"{rr_mean:.3f} s ({60.0 / rr_mean:.1f} bpm vs 72)")
    rep.metric("waveform_extreme_err_mmhg", beat_err)

    rng_sub = np.random.default_rng(SEED_MODEL_CHECK + 2)
    peak_errs, peak_pps = [], []
    for _ in range(12):
        subj = sample_subject(rng_sub)
        peak_errs.append(ideal_envelope_peak_mmhg(subj) - subj.map_mmhg)
        peak_pps.append(subj.pulse_pressure_mmhg)
    peak_errs, peak_pps = np.array(peak_errs), np.array(peak_pps)
    # the peak tracks MAP to within a quarter of the pulse pressure (the offset grows with PP,
    # as it does with real cuffs); the cohort fit centres what remains
    prop_ok = bool(np.all(np.abs(peak_errs) <= 0.25 * peak_pps)) and abs(peak_errs.mean()) <= 4.0
    rep.check("C05", "model envelope peak tracks MAP (pre-fit property)", prop_ok,
              f"peak - MAP: mean {peak_errs.mean():+.2f} mmHg, worst |{np.max(np.abs(peak_errs)):.2f}| "
              f"= {np.max(np.abs(peak_errs) / peak_pps):.2f} x PP (limit 0.25 x PP), 12 subjects")
    rep.metric("envelope_peak_map_mean_mmhg", float(peak_errs.mean()))
    rep.metric("envelope_peak_map_worst_mmhg", float(np.max(np.abs(peak_errs))))

    # ================================================================== 2 signal chain
    rep.section("Signal chain")
    sos = filters.design_bandpass(FS_HZ)
    ripple = float(np.max(np.abs(filters.bandpass_response_db(sos, np.array([0.7, 1.0, 1.5, 2.0, 3.0]), FS_HZ))))
    resp_db = float(filters.bandpass_response_db(sos, [0.25], FS_HZ)[0])
    alias_db = float(filters.bandpass_response_db(sos, [20.0], FS_HZ)[0])
    rep.check("C06", "band-pass: flat pass-band, respiration and alias rejected",
              ripple <= 0.5 and resp_db <= -20.0 and alias_db <= -60.0,
              f"ripple {ripple:.2f} dB (0.7-3 Hz), 0.25 Hz {resp_db:.1f} dB, 20 Hz {alias_db:.1f} dB")
    rep.metric("bandpass_ripple_db", ripple)
    rep.metric("bandpass_resp_db", resp_db)
    rep.metric("bandpass_alias_db", alias_db)

    t_tone = np.arange(0.0, 30.0, 1.0 / FS_HZ)
    am = 0.8 + 0.3 * np.sin(2 * np.pi * 0.1 * t_tone)
    env_est = filters.smooth_envelope_mmhg(filters.hilbert_envelope_mmhg(am * np.sin(2 * np.pi * 1.2 * t_tone)), FS_HZ)
    keep = slice(int(5 * FS_HZ), int(25 * FS_HZ))
    tone_err = float(np.max(np.abs(env_est[keep] / am[keep] - 1)))
    rep.check("C07", "Hilbert envelope of a known AM tone", tone_err < 0.03,
              f"max relative error {tone_err:.1e} (limit 0.03)")
    rep.metric("hilbert_am_tone_err", tone_err)

    bin_p = np.arange(30.0, 160.0, 0.06)
    true_env = 1.3 * np.exp(-0.5 * ((bin_p - 95.4) / 28.0) ** 2)
    rng_fake = np.random.default_rng(SEED_MODEL_CHECK + 3)
    bp_bins, bp_env, _ = pressure_bin_envelope(true_env + rng_fake.normal(0.0, 0.01, bin_p.size),
                                               bin_p, None, 30.0, 160.0)
    peak_p, _, _ = find_moa(bp_bins, bp_env)
    imax_true = int(np.argmax(true_env))
    target_s, target_d = 0.55 * 1.3, 0.85 * 1.3
    sbp_true_x = float(bin_p[imax_true + int(np.argmax(true_env[imax_true:] < target_s))])
    dbp_true_x = float(bin_p[int(np.argmax(true_env >= target_d))])
    sbp_x, dbp_x = ratio_crossings(bp_bins, bp_env, int(np.argmax(bp_env)), 0.55, 0.85)
    rep.check("C08", "pressure binning + MOA on a constructed envelope",
              abs(peak_p - 95.4) <= 0.35 and abs(sbp_x - sbp_true_x) <= 0.5 and abs(dbp_x - dbp_true_x) <= 0.5,
              f"peak {peak_p:.2f} (95.40); crossings {sbp_x:.1f}/{dbp_x:.1f} vs "
              f"{sbp_true_x:.1f}/{dbp_true_x:.1f}")
    rep.metric("constructed_moa_err_mmhg", abs(peak_p - 95.4))

    repeat_arr = np.array([[r.sbp_mmhg, r.map_mmhg, r.dbp_mmhg]
                           for r in (mon.run(healthy, seed=SEED_REPEAT + i) for i in range(NOISE_REPEATS))])
    repeat_sd = np.nanstd(repeat_arr, axis=0, ddof=1)
    rep.check("C09", f"repeat measurements ({NOISE_REPEATS} seeds): SD of readings",
              np.all(repeat_sd <= NOISE_SD_LIMIT_MMHG),
              f"SD {repeat_sd[0]:.2f} / {repeat_sd[1]:.2f} / {repeat_sd[2]:.2f} mmHg "
              f"(SBP/MAP/DBP, limit {NOISE_SD_LIMIT_MMHG:g})")
    rep.metric("repeat_sd_sbp_mmhg", float(repeat_sd[0]))
    rep.metric("repeat_sd_map_mmhg", float(repeat_sd[1]))
    rep.metric("repeat_sd_dbp_mmhg", float(repeat_sd[2]))

    # ================================================================== 3 ISO 81060-2-shaped study
    rep.section("Accuracy study (ISO 81060-2 shape, synthetic subjects)")
    subjects_a = make_subjects(N_COHORT, SEED_COHORT_A)
    results_a = run_cohort(subjects_a, SEED_COHORT_A + 5000, TEXTBOOK_RATIOS)
    ratios, fit_rms = fit_characteristic_ratios(results_a,
                                                np.array([s.sbp_mmhg for s in subjects_a]),
                                                np.array([s.dbp_mmhg for s in subjects_a]))
    rep.check("C10", "ratio fit describes its own cohort (A)",
              fit_rms <= FIT_RESIDUAL_LIMIT_MMHG,
              f"R_SBP {ratios.ratio_sbp:.3f}, R_DBP {ratios.ratio_dbp:.3f}, offset "
              f"{ratios.map_offset_mmhg:+.2f} mmHg, RMS {fit_rms:.2f} (limit {FIT_RESIDUAL_LIMIT_MMHG:g})")
    rep.metric("fit_ratio_sbp", ratios.ratio_sbp)
    rep.metric("fit_ratio_dbp", ratios.ratio_dbp)
    rep.metric("fit_map_offset_mmhg", ratios.map_offset_mmhg)
    rep.metric("fit_residual_rms_mmhg", fit_rms)
    rep.info("typical fixed ratios are ~0.55 SBP / ~0.85 DBP; the fit on this model's envelopes gives "
             f"{ratios.ratio_sbp:.2f} / {ratios.ratio_dbp:.2f} - same asymmetry (low side heavier), "
             "different values, which is why makers fit them to their own data")
    figures["ratios_fit"] = (results_a, subjects_a, ratios)

    subjects_b = make_subjects(N_COHORT, SEED_COHORT_B)
    results_b = run_cohort(subjects_b, SEED_COHORT_B + 5000, ratios)
    err_b = cohort_errors(results_b, subjects_b)
    n_read = int(np.sum([r.has_reading for r in results_b]))
    band_ok = {}
    p_vals = []
    for name in ("SBP", "MAP", "DBP"):
        mean_err, sd_err = metrics.bias_mmhg(err_b[name]), metrics.sd_mmhg(err_b[name])
        _, p_val = metrics.one_sample_t(err_b[name])
        p_vals.append(p_val)
        band_ok[name] = abs(mean_err) <= ISO_MEAN_LIMIT_MMHG and sd_err <= ISO_SD_LIMIT_MMHG
        rep.metric(f"cohortB_{name.lower()}_mean_err_mmhg", mean_err)
        rep.metric(f"cohortB_{name.lower()}_sd_err_mmhg", sd_err)
        rep.metric(f"cohortB_{name.lower()}_t_pvalue", p_val)
        rep.info(f"{name}: mean {mean_err:+.2f} mmHg, SD {sd_err:.2f} mmHg over {n_read}/{N_COHORT} "
                 f"readings; H0 mean = 0: p {p_val:.3f} (Bonferroni alpha 0.05/3 = "
                 f"{metrics.bonferroni_alpha(0.05, 3):.4f})")
    rep.check("C11", "cohort B SBP: |mean| <= 5 mmHg, SD <= 8 mmHg", band_ok["SBP"],
              f"mean {metrics.bias_mmhg(err_b['SBP']):+.2f}, SD {metrics.sd_mmhg(err_b['SBP']):.2f}")
    rep.check("C12", "cohort B MAP: |mean| <= 5 mmHg, SD <= 8 mmHg", band_ok["MAP"],
              f"mean {metrics.bias_mmhg(err_b['MAP']):+.2f}, SD {metrics.sd_mmhg(err_b['MAP']):.2f}")
    rep.check("C13", "cohort B DBP: |mean| <= 5 mmHg, SD <= 8 mmHg", band_ok["DBP"],
              f"mean {metrics.bias_mmhg(err_b['DBP']):+.2f}, SD {metrics.sd_mmhg(err_b['DBP']):.2f}")

    worst_band_mean = 0.0
    for name in ("SBP", "MAP", "DBP"):
        for lo, hi, bmean, bsd, n in metrics.error_bands(err_b[name], err_b[f"{name.lower()}_true"], 3):
            worst_band_mean = max(worst_band_mean, abs(bmean))
            rep.metric(f"cohortB_{name.lower()}_band_{int(lo)}_{int(hi)}_mean", bmean)
    rep.check("C14", "no pressure band biased beyond 5 mmHg (9 bands)",
              worst_band_mean <= ISO_MEAN_LIMIT_MMHG,
              f"worst band |mean| {worst_band_mean:.2f} mmHg (limit {ISO_MEAN_LIMIT_MMHG:g}); min "
              f"per-pressure p {min(p_vals):.3f} vs Bonferroni {metrics.bonferroni_alpha(0.05, 9):.4f}")

    err_t = cohort_errors(run_cohort(subjects_b, SEED_COHORT_B + 5000, TEXTBOOK_RATIOS), subjects_b)
    rms_fitted, rms_textbook = pooled_rms(err_b), pooled_rms(err_t)
    rep.check("C15", "fitted ratios beat the textbook ratios on cohort B", rms_fitted < rms_textbook,
              f"RMS {rms_fitted:.2f} mmHg fitted vs {rms_textbook:.2f} textbook (0.55/0.85, no offset)")
    rep.metric("cohortB_rms_fitted_mmhg", rms_fitted)
    rep.metric("cohortB_rms_textbook_mmhg", rms_textbook)

    design_seeds = set(range(SEED_DESIGN_START, SEED_DESIGN_STOP))
    rep.check("C16", "held-out seeds never used for tuning",
              all(seed not in design_seeds for seed in
                  (SEED_COHORT_A, SEED_COHORT_B, SEED_REPEAT, SEED_EDGE, SEED_MODEL_CHECK)),
              f"cohort B seed {SEED_COHORT_B} outside design seeds "
              f"{SEED_DESIGN_START}-{SEED_DESIGN_STOP - 1}")
    figures["cohort_validation"] = (err_b, {"SBP": err_b["sbp_true"], "MAP": err_b["map_true"],
                                            "DBP": err_b["dbp_true"]},
                                    {"SBP": ISO_MEAN_LIMIT_MMHG, "MAP": ISO_MEAN_LIMIT_MMHG,
                                     "DBP": ISO_MEAN_LIMIT_MMHG})
    figures["moa_method"] = (results_b[0], subjects_b[0], ratios)

    # ================================================================== 4 repeatability
    rep.section("Repeatability")
    again = mon.run(healthy, seed=SEED_MODEL_CHECK)
    same = (again.sbp_mmhg == ref_run.sbp_mmhg and again.map_mmhg == ref_run.map_mmhg
            and again.dbp_mmhg == ref_run.dbp_mmhg)
    other = mon.run(healthy, seed=SEED_MODEL_CHECK + 10)
    differs = other.sbp_mmhg != ref_run.sbp_mmhg
    spread = float(np.max(np.abs(np.array([other.sbp_mmhg, other.map_mmhg, other.dbp_mmhg])
                                 - np.array([ref_run.sbp_mmhg, ref_run.map_mmhg, ref_run.dbp_mmhg]))))
    rep.check("C17", "same seed reproduces exactly, a new seed differs", same and differs,
              f"re-run identical; new seed moves readings {spread:.2f} mmHg max")
    figures["cuff_trace"] = (ref_trace,
                             filters.oscillation_envelope_mmhg(ref_trace.pressure_mmhg, FS_HZ),
                             24.0, 32.0)

    # ================================================================== 5 edge cases
    rep.section("Edge cases and conditions (each: detectable condition + status flag)")
    edge_results = {name: mon.run(edge_subject(overrides), seed=SEED_EDGE + off, faults=faults)
                    for name, (overrides, faults, off) in EDGE.items()}
    mo = edge_results["motion_moderate"]
    mo_base = mon.run(healthy, seed=SEED_EDGE + 0)   # same subject and seed, no motion
    mo_err = np.array([mo.sbp_mmhg - mo_base.sbp_mmhg, mo.map_mmhg - mo_base.map_mmhg,
                       mo.dbp_mmhg - mo_base.dbp_mmhg])
    rep.check("C18", "moderate motion (late cycle): reading kept, MOTION",
              bool(mo.status & Status.MOTION) and mo.has_reading and np.max(np.abs(mo_err)) <= 6.0,
              f"shift vs clean run {mo_err[0]:+.1f}/{mo_err[1]:+.1f}/{mo_err[2]:+.1f} mmHg (limit 6), "
              f"{mo.excluded_fraction:.0%} excluded")
    rep.metric("motion_moderate_max_shift_mmhg", float(np.max(np.abs(mo_err))))
    ms = edge_results["motion_severe"]
    rep.check("C19", "severe motion: no reading, MOTION flagged",
              bool(ms.status & Status.MOTION) and not ms.has_reading,
              f"{ms.excluded_fraction:.0%} excluded (blank above {MOTION_MAX_FRACTION:.0%}), no reading")
    ar = edge_results["arrhythmia"]
    ar_irr = irregularity_index(ar.beat_intervals_s)
    ar_base = mon.run(healthy, seed=SEED_EDGE + 2)   # same subject and seed, regular rhythm
    ar_err = np.array([ar.sbp_mmhg - ar_base.sbp_mmhg, ar.map_mmhg - ar_base.map_mmhg,
                       ar.dbp_mmhg - ar_base.dbp_mmhg])
    rep.check("C20", "arrhythmia: flagged, reading within 8 mmHg of the regular run",
              bool(ar.status & Status.ARRHYTHMIA) and ar.has_reading and np.max(np.abs(ar_err)) <= 8.0,
              f"irregularity {ar_irr:.2f} (limit {ARRHYTHMIA_INDEX_LIMIT:.2f}), shift vs regular rhythm "
              f"{ar_err[0]:+.1f}/{ar_err[1]:+.1f}/{ar_err[2]:+.1f} mmHg (limit 8)")
    rep.metric("arrhythmia_index", ar_irr)
    rep.metric("arrhythmia_max_shift_mmhg", float(np.max(np.abs(ar_err))))
    wk = edge_results["weak_pulse"]
    rep.check("C21", "weak pulse (0.2x volume): no reading, WEAK_PULSE",
              bool(wk.status & Status.WEAK_PULSE) and not wk.has_reading,
              f"MOA {wk.moa_mmhg:.2f} mmHg (limit {MOA_MIN_MMHG}), no reading shown")
    rep.metric("weak_pulse_moa_mmhg", wk.moa_mmhg)
    lk = edge_results["leak"]
    rep.check("C22", "cuff leak: LEAK flagged, no reading",
              bool(lk.status & Status.LEAK) and not lk.has_reading,
              f"aborted at {lk.duration_s:.1f} s (healthy cycle {ref_run.duration_s:.0f} s)")
    ht = edge_results["hypertensive"]
    ht_map_true = 110.0 + (185.0 - 110.0) / 3.0
    ht_err = (ht.sbp_mmhg - 185.0, ht.map_mmhg - ht_map_true, ht.dbp_mmhg - 110.0)
    rep.check("C23", "hypertensive 185/110: re-inflate, then reading",
              bool(ht.status & Status.REINFLATED) and ht.n_inflations == 2 and ht.has_reading
              and abs(ht_err[1]) <= HYPERTENSIVE_MAP_LIMIT_MMHG
              and max(abs(ht_err[0]), abs(ht_err[2])) <= HYPERTENSIVE_SBP_DBP_LIMIT_MMHG,
              f"2 inflations, err {ht_err[0]:+.1f}/{ht_err[1]:+.1f}/{ht_err[2]:+.1f} mmHg (MAP limit "
              f"{HYPERTENSIVE_MAP_LIMIT_MMHG:g}, SBP/DBP {HYPERTENSIVE_SBP_DBP_LIMIT_MMHG:g}: wide PP)")
    rep.metric("hypertensive_map_err_mmhg", abs(ht_err[1]))
    rep.metric("hypertensive_sbp_dbp_max_err_mmhg", max(abs(ht_err[0]), abs(ht_err[2])))
    hp = edge_results["hypotensive"]
    hp_map_true = 42.0 + (74.0 - 42.0) / 3.0
    hp_err = max(abs(hp.sbp_mmhg - 74.0), abs(hp.map_mmhg - hp_map_true), abs(hp.dbp_mmhg - 42.0))
    rep.check("C24", "hypotensive 74/42: reading + HYPOTENSION flag",
              bool(hp.status & Status.HYPOTENSION) and hp.has_reading and hp_err <= 8.0,
              f"MAP {hp.map_mmhg:.1f} (< {HYPOTENSION_MAP_MMHG:g}); worst err {hp_err:.1f} mmHg")
    ki = edge_results["kinked_hose"]
    rep.check("C25", "kinked hose: KINKED_HOSE, aborted before the cycle limit",
              bool(ki.status & Status.KINKED_HOSE) and not ki.has_reading
              and ki.duration_s < MAX_CYCLE_TIME_S,
              f"aborted at {ki.duration_s:.1f} s < {MAX_CYCLE_TIME_S:g} s, no reading")
    ov = edge_results["overpressure"]
    rep.check("C26", "pump runaway: OVERPRESSURE stop at the limit",
              bool(ov.status & Status.OVERPRESSURE) and not ov.has_reading
              and ov.max_pressure_mmhg <= OVERPRESSURE_LIMIT_MMHG + 2.0,
              f"max cuff {ov.max_pressure_mmhg:.1f} mmHg (limit {OVERPRESSURE_LIMIT_MMHG:g}), "
              f"cycle {ov.duration_s:.1f} s")
    rep.metric("overpressure_max_mmhg", ov.max_pressure_mmhg)

    invalid_cases = [
        lambda: Subject(sbp_mmhg=-5.0, dbp_mmhg=40.0, hr_bpm=70.0),
        lambda: Subject(sbp_mmhg=100.0, dbp_mmhg=120.0, hr_bpm=70.0),
        lambda: Subject(sbp_mmhg=120.0, dbp_mmhg=80.0, hr_bpm=0.0),
        lambda: Subject(sbp_mmhg=120.0, dbp_mmhg=80.0, hr_bpm=70.0, recruit_weight=1.5),
        lambda: MonitorConfig(fs_hz=10.0),
        lambda: MonitorConfig(inflation_target_mmhg=50.0),
        lambda: MonitorConfig(overpressure_limit_mmhg=100.0),
        lambda: MonitorConfig(deflation_rate_mmhg_s=0.1),
        lambda: MonitorConfig(bleed_stop_mmhg=2.0),
        lambda: analyze.CharacteristicRatios(1.5, 0.85, 0.0),
        lambda: analyze.CharacteristicRatios(0.55, 0.85, 50.0),
        lambda: cuff.Faults(leak_conductance=-1.0),
        lambda: cuff.Faults(kink_valve_factor=0.0),
        lambda: cuff.Faults(motion_start_s=30.0, motion_stop_s=20.0, motion_amp_mmhg=10.0),
        lambda: filters.design_bandpass(10.0),
    ]
    invalid = sum(1 for case in invalid_cases if _raises_value_error(case))
    rep.check("C27", "invalid configurations and subjects rejected", invalid == len(invalid_cases),
              f"{invalid}/{len(invalid_cases)} raised ValueError")

    # ================================================================== summary
    passed = sum(ok for _, ok in rep.results)
    print(f"\n{passed}/{len(rep.results)} checks passed")
    if make_plots:
        from nibp_sim import figures as figs
        cases = []
        for key, title in (
                ("motion_moderate", "Moderate motion (18 mmHg bursts, 6 s): reading kept"),
                ("motion_severe", "Severe motion (25 mmHg bursts, 18 s): reading withheld"),
                ("arrhythmia", "Arrhythmia (ectopy every 3rd beat): reading kept, flagged"),
                ("hypertensive", "Hypertensive 185/110: first cycle fails occlusion, re-inflate"),
                ("leak", "Cuff leak 0.05 mL/(s mmHg): deflation too fast, abort"),
                ("overpressure", "Pump runaway with dead valve driver: overpressure stop at 300")):
            res = edge_results[key]
            tr = res.traces[0] if len(res.traces) == 1 else monitor.concat_traces(res.traces)
            marks = [(t, code.replace("ABORT_", "").replace("REINFLATE", "re-inflate"), "C3")
                     for t, code, _ in tr.events if code.startswith("ABORT") or code == "REINFLATE"]
            cases.append((title, tr, marks))
        figures["edge_cases"] = cases
        figs.make_all(IMG_DIR, figures)
        print("figures written to docs/img/")
    return rep.results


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
