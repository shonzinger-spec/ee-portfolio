"""Validation script for the hearing-aid multi-band dynamic range compressor
(simulation only; no hardware, no hearing aid, no compliance claim).

Runs the full chain - input guard, DC/rumble high-pass, 7-band Linkwitz-Riley
crossover tree with an exactly flat power sum, per-band look-ahead envelope
detectors with attack/release time constants, soft-knee compression laws with
ratio slopes and reduction ceilings under NAL-R style prescriptive gains, and
a broadband look-ahead output limiter - against synthetic acoustic scenes
(whispers, shouts, door-slam impulses). Then checks the crossover arithmetic,
the envelope dynamics, the compression law against hand-computed values, the
scenes, the latency budget and every detectable condition. Prints one PASS/FAIL
line per check plus METRIC lines and saves the figures to docs/img/. Exit code
0 means every check passed.

    python3 main.py            # full run with figures
    python3 main.py --no-plot  # checks only

IEC 60118-0 / ANSI S3.22 shape the MEASUREMENTS ONLY (tone-burst attack/release
stimuli, steady-state input/output curves, a < 10 ms total-latency design
target); nothing here is a compliance claim about any device, and the
audiogram, levels and 0 dBFS <-> 100 dB SPL mapping are synthetic design
choices so the example has something to compress.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

from hearing_dsp import (
    BAND_EDGE_FREQS_HZ, CompressorConfig, DBFS_TO_DB_SPL, DEFAULT_AUDIOGRAM_DB_HL,
    FS_HZ, HARD_GUARD, HearingAidPipeline, NALR_K_DB,
    NALR_K_FREQS_HZ, NALR_REF_FREQS_HZ, OutputLimiter, RAIL, Status,
    AttackReleaseDetector, amplitude_for_dbfs, band_center_freqs_hz,
    band_group_delay_s, band_power_sum_deviation, band_response_db, dbfs_for_db_spl,
    design_band_sections, design_edge_pair, gain_reduction_db,
    knee_ceiling_level_db, lookahead_samples, make_programme, nalr_k_db,
    nal_r_target_gain_db, one_pole_coeff, pipeline_for_fs, sanitize_input,
    single_impulse, speech_shaped_noise, step_reach_fraction, tone_burst,
    validate_edges, wide_burst,
)
from scipy import signal as sp_signal

# ----------------------------------------------------------------------------------------
# Configuration: every constant and seed used by the checks (hard literals that
# mirror the CompressorConfig defaults, so the checks pin the DESIGN values)
# ----------------------------------------------------------------------------------------
FS_CHECK_HZ = FS_HZ                   # 16 kHz: 8 kHz audio bandwidth
BAND_EDGES_HZ = BAND_EDGE_FREQS_HZ    # (150, 300, 600, 1200, 2400, 4800) -> 7 bands
INPUT_HPF_HZ = 80.0                   # DC / rumble rejection
LOOKAHEAD_MS = 3.0                    # per-band audio delay (gain anticipates)
ATTACK_MS = 5.0                       # envelope attack time constant
RELEASE_MS = 100.0                    # envelope release time constant
THRESHOLD_DBFS = -46.0                # compression threshold (54 dB SPL equiv.)
KNEE_WIDTH_DB = 8.0                   # soft-knee width
COMP_RATIO = 2.0                      # compression ratio above the knee
MAX_REDUCTION_DB = 18.0               # per-band gain-reduction ceiling
LIMITER_CEILING_DBFS = -1.0           # output ceiling
LIMITER_RELEASE_MS = 60.0
LIMITER_LOOKAHEAD_MS = 2.0
AUDIOGRAM_DB_HL = DEFAULT_AUDIOGRAM_DB_HL   # synthetic sloping loss, one per band

CFG = CompressorConfig()

# Scene levels (synthetic calibration: 0 dBFS amplitude <-> 100 dB SPL)
WHISPER_DB_SPL = 45.0
SHOUT_DB_SPL = 90.0
QUIET_DB_SPL = 40.0
SLAM_DB_SPL = 98.0                    # wide-burst PEAK level
CLIP_TONE_DB_SPL = 110.0              # beyond the ADC rails on purpose

# Check limits
POWER_SUM_TOL = 1e-9                  # eq. 3 flatness (measured ~1e-13)
EDGE_TOL_DB = 0.6                     # band edge levels: -3.0 +/- 0.6 dB
OOB_LIMIT_DB = -6.0                   # response at a neighbour's centre
GD_LIMIT_MS = 3.5                     # per-band group delay bound
PARTITION_TOL_DB = 0.10               # noise energy partition
ATTACK_TOL_FRAC = 0.30                # 10-90 attack vs ln(9)*tau (sine-quantised)
RELEASE_TOL_FRAC = 0.10               # 10-90 release vs ln(9)*tau (true step)
DB_PER_TAU_TOL_DB = 0.30              # release decay: 20/log10(e) dB per tau
OVERSHOOT_ON_MAX_DB = 5.0             # burst overshoot with look-ahead
OVERSHOOT_OFF_MIN_DB = 6.0            # burst overshoot without look-ahead
IO_LAW_TOL_DB = 0.15                  # (env, reduction) on the designed law
IO_PATH_TOL_DB = 0.15                 # output rms vs gain-trajectory prediction
RATIO_SLOPE_TOL = 0.03                # fitted slope vs 1/R
KNEE_SLOPE_BELOW = (0.05, 0.30)       # dReduction/dEnv just below the threshold
KNEE_SLOPE_ABOVE = (0.25, 0.55)       # ...and just above (soft-knee continuity)
THD_LIMIT = 0.01                      # band output THD on a steady tone
INTERBAND_SHIFT_DB = 0.10             # bass tone must not move treble gain
LATENCY_TARGET_MS = 10.0              # hearing-aid style total-latency target
LATENCY_SLACK_MS = 1.0                # measurement slack over the budget
RECOVERY_WINDOW_S = 0.5               # post-slam gain-recovery observation point
RECOVERY_TOL_DB = 1.5                 # gain back near prescriptive after release
WHISPER_GAIN_TOL_DB = 0.05            # whisper: gain == prescriptive
WHISPER_LEVEL_TOL_DB = 0.30           # whisper: output == prescribed boost
SHOUT_MIN_REDUCTION_DB = 5.0          # shout: every band reduces
WINDUP_TOL_DB = 0.20                  # limiter steady-state drift
DC_RESIDUE_LIMIT = 1e-3               # DC offset rejection at the output
DENORMAL_AMP = 1e-200                 # sub-audio probe (~ -4000 dBFS)

IMG_DIR = Path(__file__).resolve().parent / "docs" / "img"

# Seeds. 8090-8099 are the forbidden design block (no threshold or limit below
# was chosen on them - the checks are analytic or use fixed probe levels; the
# noise scenes use seeds outside the block and were never tuned on).
SEED_PROGRAMME = 8110                 # whisper/shout/slam programme
SEED_SUSTAINED = 8111                 # sustained too-loud noise (E04/E06)
SEED_PARTITION = 8112                 # white-noise energy partition (S04)
SEED_LEAK = 8113                      # inter-band modulation probe (C06)

IO_LEVELS_AMP = (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0)
KNEE_TARGETS_DB = (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0)   # env offsets from T


class Report:
    """One PASS/FAIL line per check, METRIC lines for the numbers, info for
    context."""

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
    print("Configuration")
    print(f"  audio: mono, {FS_CHECK_HZ:g} Hz (8 kHz bandwidth), ADC rails "
          f"+/- {RAIL:g}, input HPF {INPUT_HPF_HZ:g} Hz, 0 dBFS <-> "
          f"{DBFS_TO_DB_SPL:g} dB SPL (synthetic calibration)")
    print(f"  crossover: 2nd-order Linkwitz-Riley (Butterworth Q 0.707) tree over "
          f"edges {', '.join(f'{e:g}' for e in BAND_EDGES_HZ)} Hz -> 7 bands, "
          f"exactly flat power sum")
    print(f"  per-band AGC: look-ahead {LOOKAHEAD_MS:g} ms (audio delayed, gain "
          f"anticipates), attack {ATTACK_MS:g} ms / release {RELEASE_MS:g} ms "
          f"one-pole, threshold {THRESHOLD_DBFS:g} dBFS env, soft knee "
          f"{KNEE_WIDTH_DB:g} dB, ratio {COMP_RATIO:g}:1, reduction ceiling "
          f"{MAX_REDUCTION_DB:g} dB")
    print(f"  prescriptive: NAL-R (Byrne & Dillon 1986) on synthetic audiogram "
          f"{'/'.join(f'{h:g}' for h in AUDIOGRAM_DB_HL)} dB HL -> gains "
          f"{'/'.join(f'{g:+.1f}' for g in nal_r_target_gain_db(AUDIOGRAM_DB_HL, band_center_freqs_hz(BAND_EDGES_HZ, FS_CHECK_HZ)))} dB")
    print(f"  output limiter: ceiling {LIMITER_CEILING_DBFS:g} dBFS, release "
          f"{LIMITER_RELEASE_MS:g} ms, look-ahead {LIMITER_LOOKAHEAD_MS:g} ms, "
          f"hard guard {HARD_GUARD:g}")
    print(f"  scenes: whisper {WHISPER_DB_SPL:g} dB SPL, shout {SHOUT_DB_SPL:g}, "
          f"quiet {QUIET_DB_SPL:g}, door slam {SLAM_DB_SPL:g} peak, rail-clip "
          f"tone {CLIP_TONE_DB_SPL:g}; speech-shaped noise, 4 Hz syllabic AM")
    print(f"  seeds: design block 8090-8099 forbidden and unused; programme "
          f"{SEED_PROGRAMME}, sustained {SEED_SUSTAINED}, partition "
          f"{SEED_PARTITION}, leakage {SEED_LEAK}")


def build_pipeline() -> HearingAidPipeline:
    return HearingAidPipeline(CFG)


def band_steady(res, band_idx, fs_hz: float, start_s: float = 0.5,
                end_s: float = 0.75):
    """Median gain / reduction / envelope level over the steady window."""
    seg = slice(int(start_s * fs_hz), int(end_s * fs_hz))
    gain_db = float(np.median(res.band_gain_db[band_idx][seg]))
    red_db = float(np.median(res.band_reduction_db[band_idx][seg]))
    env = float(np.median(res.band_env[band_idx][seg]))
    env_db = 20.0 * np.log10(max(env, 1e-300))
    return gain_db, red_db, env_db


def run_checks(make_plots=True):
    rep = Report()
    print("Hearing-aid multiband compressor 16 - main.py (synthetic audio; "
          "simulation only, no hardware, no compliance claim)")
    print_configuration()
    figures = {}
    fs = FS_CHECK_HZ

    # ================================================================== 1 crossover bank
    rep.section("Crossover filter bank")
    sections = design_band_sections(BAND_EDGES_HZ, fs)
    centers = band_center_freqs_hz(BAND_EDGES_HZ, fs)
    n_bands = len(sections)
    edges_with_bounds = [(None, BAND_EDGES_HZ[0])] + [
        (a, b) for a, b in zip(BAND_EDGES_HZ, BAND_EDGES_HZ[1:])
    ] + [(BAND_EDGES_HZ[-1], None)]

    # S01: every band sits at -3 dB on its own edges and is down at neighbours
    fgrid = np.geomspace(5.0, 0.499 * fs, 8000)
    resp = band_response_db(sections, fgrid, fs)
    edge_worst = 0.0
    for b, (lo, hi) in enumerate(edges_with_bounds):
        for e in (lo, hi):
            if e is None:
                continue
            level = float(resp[b][np.argmin(np.abs(fgrid - e))])
            edge_worst = max(edge_worst, abs(level + 3.0))
    oob_worst = -1e9
    for b in range(n_bands):
        for nb in (b - 1, b + 1):
            if 0 <= nb < n_bands:
                level = float(resp[b][np.argmin(np.abs(fgrid - centers[nb]))])
                oob_worst = max(oob_worst, level)
    rep.check("S01", "band edges at -3 dB, neighbours' centres rejected",
              edge_worst <= EDGE_TOL_DB and oob_worst <= OOB_LIMIT_DB,
              f"worst edge level {-3.0 - edge_worst:+.2f}/{-3.0 + edge_worst:+.2f} dB "
              f"band (tol +/-{EDGE_TOL_DB:g}); worst neighbour-centre response "
              f"{oob_worst:.1f} dB (limit {OOB_LIMIT_DB:g})")
    rep.metric("crossover_edge_worst_dev_db", edge_worst)
    rep.metric("crossover_oob_worst_db", oob_worst)

    # S02: the power sum is exactly flat (eq. 3)
    dev = band_power_sum_deviation(sections, fgrid, fs)
    rep.check("S02", "power sum |H_b(f)|^2 sums to 1 at every frequency",
              dev <= POWER_SUM_TOL,
              f"max |sum - 1| = {dev:.2e} over {fgrid.size} frequencies "
              f"(tol {POWER_SUM_TOL:g}) - the complementary-tree identity")
    rep.metric("crossover_power_sum_max_dev", dev)

    # S03: group delays bounded; one pair exactly complementary (eq. 1)
    gd_ms = [1e3 * band_group_delay_s(sos, c, fs)
             for sos, c in zip(sections, centers)]
    lp, hp = design_edge_pair(1200.0, fs)
    _, Hl = sp_signal.sosfreqz(lp, worN=fgrid, fs=fs)
    _, Hh = sp_signal.sosfreqz(hp, worN=fgrid, fs=fs)
    pair_dev = float(np.max(np.abs(np.abs(Hl) ** 2 + np.abs(Hh) ** 2 - 1.0)))
    rep.check("S03", "group delay bounded; edge pair exactly complementary",
              max(gd_ms) <= GD_LIMIT_MS and pair_dev <= 1e-12,
              f"per-band group delay "
              f"{'/'.join(f'{g:.2f}' for g in gd_ms)} ms (max {max(gd_ms):.2f}, "
              f"limit {GD_LIMIT_MS:g}); pair |LP|^2+|HP|^2-1 max {pair_dev:.1e}")
    rep.metric("crossover_max_group_delay_ms", max(gd_ms))

    # S04: streaming == batch, no pre-response, energy partition on real noise
    rng_s4 = np.random.default_rng(SEED_PARTITION)
    x_noise = rng_s4.standard_normal(int(2.0 * fs))
    pipe_s4 = build_pipeline()
    res = pipe_s4.process(x_noise)
    x_hp = sp_signal.sosfilt(pipe_s4.input_hp_sos, x_noise)
    batch = np.column_stack([sp_signal.sosfilt(sos, x_hp) for sos in sections])
    block = 777                                  # awkward block size on purpose
    zi_hp = np.zeros((pipe_s4.input_hp_sos.shape[0], 2))
    zi_bands = [np.zeros((sos.shape[0], 2)) for sos in sections]
    streamed = []
    for start in range(0, x_noise.size, block):
        y_hp, zi_hp = sp_signal.sosfilt(pipe_s4.input_hp_sos,
                                        x_noise[start:start + block], zi=zi_hp)
        cols = []
        for b, sos in enumerate(sections):
            y_b, zi_bands[b] = sp_signal.sosfilt(sos, y_hp, zi=zi_bands[b])
            cols.append(y_b)
        streamed.append(np.column_stack(cols))
    streamed = np.vstack(streamed)
    in_power = float(np.mean(x_hp ** 2))
    band_powers = np.mean(batch ** 2, axis=0)
    partition_db = 10.0 * np.log10(float(band_powers.sum()) / max(in_power, 1e-300))
    rep.check("S04", "streaming == batch; noise energy fully partitioned",
              np.array_equal(batch, streamed) and abs(partition_db) <= PARTITION_TOL_DB,
              f"blockwise sosfilt with carried state bit-identical "
              f"({block}-sample blocks); band powers sum to input within "
              f"{partition_db:+.4f} dB (tol {PARTITION_TOL_DB:g})")
    rep.metric("noise_partition_dev_db", partition_db)
    figures["crossover"] = (sections, fgrid, resp, centers, gd_ms, dev)

    # ================================================================== 2 envelopes
    rep.section("Envelope detectors and look-ahead")
    pipe = build_pipeline()          # fresh instance: detector state starts at 0

    # A01: coefficients exact; step reaches 1-e^-1 after one tau
    a_att_hand = 1.0 - np.exp(-1.0 / (ATTACK_MS * 1e-3 * fs))
    det = AttackReleaseDetector(ATTACK_MS, RELEASE_MS, fs)
    reach = step_reach_fraction(a_att_hand, int(round(ATTACK_MS * 1e-3 * fs)))
    rep.check("A01", "one-pole coefficients exact; 63 % of the step after tau",
              abs(det.a_attack - a_att_hand) <= 1e-15
              and abs(reach - (1.0 - np.exp(-1.0))) <= 2e-3,
              f"a_attack(5 ms, 16 kHz) = {det.a_attack:.9f} = 1-exp(-1/80) "
              f"(exact); step after one tau {reach:.4f} vs 1-1/e "
              f"{1 - np.exp(-1.0):.4f}")

    # A02: 10-90 attack / release against ln(9)*tau on a tone burst (IEC-style
    # burst stimulus; the measurement is on the band-3 gain trajectory)
    b3 = 3
    fc3 = centers[b3]
    _, H3 = sp_signal.sosfreqz(sections[b3], worN=np.array([fc3]), fs=fs)
    H3abs = float(np.abs(H3[0]))
    _, Hhp3 = sp_signal.sosfreqz(pipe.input_hp_sos, worN=np.array([fc3]), fs=fs)
    H3abs *= float(np.abs(Hhp3[0]))
    amp_burst = 10.0 ** ((THRESHOLD_DBFS + 20.0) / 20.0) * np.pi / 2.0 / H3abs
    burst = tone_burst(fs, fc3, 20.0 * np.log10(amp_burst),
                       on_s=2.0, off_s=2.0, ramp_ms=0.5)
    res_burst = pipe.process(np.concatenate([np.zeros(int(0.05 * fs)), burst]))
    g3 = res_burst.band_gain_db[b3]
    onset = int(0.05 * fs)
    pre = float(np.mean(g3[onset - 800:onset - 10]))
    steady_a = float(np.mean(g3[onset + int(0.6 * fs):onset + int(0.95 * fs)]))
    span = pre - steady_a
    win_a = g3[onset:onset + int(1.0 * fs)]
    i10 = onset + int(np.argmax(win_a <= pre - 0.10 * span))
    i90 = onset + int(np.argmax(win_a <= pre - 0.90 * span))
    attack_ms = (i90 - i10) / fs * 1e3
    off = onset + int(2.0 * fs)
    seg_r = g3[off:off + int(1.6 * fs)]
    post = float(np.mean(seg_r[int(1.3 * fs):]))
    span_r = post - g3[off]
    j10 = off + int(np.argmax(seg_r >= g3[off] + 0.10 * span_r))
    j90 = off + int(np.argmax(seg_r >= g3[off] + 0.90 * span_r))
    release_ms = (j90 - j10) / fs * 1e3
    design_attack = np.log(9.0) * ATTACK_MS
    design_release = np.log(9.0) * RELEASE_MS
    rep.check("A02", "attack/release 10-90 match ln(9)*tau",
              abs(attack_ms - design_attack) <= ATTACK_TOL_FRAC * design_attack
              and abs(release_ms - design_release) <= RELEASE_TOL_FRAC
              * design_release,
              f"attack {attack_ms:.2f} ms vs ln(9)x{ATTACK_MS:g} = "
              f"{design_attack:.2f} (tol {ATTACK_TOL_FRAC:.0%}; the tone's "
              f"envelope rises in half-period quanta), release {release_ms:.2f} ms "
              f"vs {design_release:.2f} (tol {RELEASE_TOL_FRAC:.0%})")
    rep.metric("attack_10_90_ms", attack_ms)
    rep.metric("release_10_90_ms", release_ms)
    figures["envelope"] = (res_burst, g3, onset, off, attack_ms, release_ms,
                           design_attack, design_release)

    # A03: look-ahead anticipates the attack (output overshoot comparison)
    def burst_overshoot(pipeline):
        r = pipeline.process(
            np.concatenate([np.zeros(int(0.05 * fs)),
                            tone_burst(fs, fc3, 20.0 * np.log10(amp_burst),
                                       on_s=0.5, off_s=0.5, ramp_ms=0.5)]),
            record_bands=True)
        ob = r.band_output[b3]
        env_fast = AttackReleaseDetector(1.0, 1.0, fs).process(ob)[1]
        onset_b = int(0.05 * fs)
        stead = float(np.median(env_fast[onset_b + int(0.30 * fs):
                                         onset_b + int(0.45 * fs)]))
        peak = float(env_fast[onset_b:onset_b + int(0.08 * fs)].max())
        return 20.0 * np.log10(peak / stead)

    os_on = burst_overshoot(pipe)
    os_off = burst_overshoot(HearingAidPipeline(replace(CFG, lookahead_ms=0.0)))
    rep.check("A03", "look-ahead: burst overshoot cut vs no look-ahead",
              os_on <= OVERSHOOT_ON_MAX_DB and os_off >= OVERSHOOT_OFF_MIN_DB,
              f"overshoot with {LOOKAHEAD_MS:g} ms look-ahead {os_on:.2f} dB "
              f"(<= {OVERSHOOT_ON_MAX_DB:g}), without {os_off:.2f} dB "
              f"(>= {OVERSHOOT_OFF_MIN_DB:g}) - the gain is already "
              f"{min(100.0, 100.0 * (1 - np.exp(-LOOKAHEAD_MS / ATTACK_MS))):.0f}% "
              f"engaged at onset")
    rep.metric("overshoot_with_lookahead_db", os_on)
    rep.metric("overshoot_without_lookahead_db", os_off)

    # A04: release decays 20/log10(e) dB per tau (eq. 6)
    tau_n = int(round(RELEASE_MS * 1e-3 * fs))
    env3 = res_burst.band_env[b3]
    e0 = float(np.mean(env3[off - 200:off]))
    e1 = float(env3[off + tau_n])
    drop_db = 20.0 * np.log10(e0 / e1)
    design_drop = 20.0 / np.log(10.0)
    rep.check("A04", "release falls 8.69 dB per tau (dB-per-time behaviour)",
              abs(drop_db - design_drop) <= DB_PER_TAU_TOL_DB,
              f"envelope drop over one tau: {drop_db:.3f} dB vs design "
              f"{design_drop:.3f} dB = 20/log10(e); linear-domain one-pole "
              f"-> geometric decay")
    rep.metric("release_db_per_tau", drop_db)

    # ================================================================== 3 compression law
    rep.section("Compression law (static curves, ratio, knee, ceiling, NAL-R)")
    levels = np.asarray(IO_LEVELS_AMP)

    # C01: (env, reduction) on the designed law; output path gain-honest
    worst_law = 0.0
    worst_path = 0.0
    io_points = {}
    for b in range(n_bands):
        fc = centers[b]
        _, Hb = sp_signal.sosfreqz(sections[b], worN=np.array([fc]), fs=fs)
        Hbabs = float(np.abs(Hb[0]))
        _, Hhb = sp_signal.sosfreqz(pipe.input_hp_sos, worN=np.array([fc]), fs=fs)
        Hbabs *= float(np.abs(Hhb[0]))
        pts_env, pts_red, pts_meas, pts_pred = [], [], [], []
        for amp in levels:
            x = amp * np.sin(2.0 * np.pi * fc * np.arange(int(0.8 * fs)) / fs)
            r = pipe.process(x, record_bands=True)
            g_db, red_db, env_db = band_steady(r, b, fs)
            red_design = float(gain_reduction_db(env_db, THRESHOLD_DBFS,
                                                 KNEE_WIDTH_DB, COMP_RATIO,
                                                 MAX_REDUCTION_DB))
            seg = slice(int(0.5 * fs), int(0.75 * fs))
            gain_lin = 10.0 ** (r.band_gain_db[b][seg] / 20.0)
            out_pred = Hbabs * amp * float(np.sqrt(np.mean(gain_lin ** 2))) \
                / np.sqrt(2.0)
            out_meas = float(np.sqrt(np.mean(r.band_output[b][seg] ** 2)))
            worst_law = max(worst_law, abs(red_db - red_design))
            worst_path = max(worst_path, abs(20.0 * np.log10(
                max(out_meas, 1e-12) / max(out_pred, 1e-12))))
            pts_env.append(env_db)
            pts_red.append(red_db)
            pts_meas.append(20.0 * np.log10(max(out_meas, 1e-12)))
            pts_pred.append(out_pred)
        in_db = 20.0 * np.log10(np.asarray(levels) * Hbabs / np.sqrt(2.0))
        io_points[b] = (np.array(pts_env), np.array(pts_red),
                        np.array(pts_meas), in_db, levels.copy())
    rep.check("C01", "steady-state I/O matches the designed law per band",
              worst_law <= IO_LAW_TOL_DB and worst_path <= IO_PATH_TOL_DB,
              f"worst |measured reduction - law(env)| {worst_law:.3f} dB and "
              f"worst output-path error {worst_path:.3f} dB over "
              f"{n_bands} bands x {levels.size} levels (tols "
              f"{IO_LAW_TOL_DB:g}/{IO_PATH_TOL_DB:g})")
    rep.metric("io_law_worst_dev_db", worst_law)
    rep.metric("io_path_worst_dev_db", worst_path)
    figures["io"] = io_points

    # C02: measured compression ratio slope in the linear region
    b = b3
    env_b, red_b, meas_b, in_b, amps_b = io_points[b]
    lo_env = THRESHOLD_DBFS + 0.5 * KNEE_WIDTH_DB + 5.0
    hi_env = THRESHOLD_DBFS + 0.5 * KNEE_WIDTH_DB \
        + (MAX_REDUCTION_DB - 2.0) / (1.0 - 1.0 / COMP_RATIO)
    sel = (env_b >= lo_env) & (env_b <= hi_env)
    slope = float(np.polyfit(env_b[sel], meas_b[sel], 1)[0])
    ratio_meas = 1.0 / slope
    rep.check("C02", "compressed-region slope = 1/R (R = 2:1)",
              sel.sum() >= 3 and abs(slope - 1.0 / COMP_RATIO) <= RATIO_SLOPE_TOL,
              f"fit over {int(sel.sum())} levels with env in [{lo_env:.0f}, "
              f"{hi_env:.0f}] dBFS: slope {slope:.4f} vs 1/{COMP_RATIO:g} = "
              f"{1.0 / COMP_RATIO:g} (tol {RATIO_SLOPE_TOL:g}) -> measured ratio "
              f"{ratio_meas:.2f}:1")
    rep.metric("measured_compression_ratio", ratio_meas)

    # C03: soft-knee signature - the slope of reduction vs env just below and
    # above the threshold (continuity of dD/dL at the knee edges)
    def env_red_at(band, amp):
        x = amp * np.sin(2.0 * np.pi * centers[band]
                         * np.arange(int(0.8 * fs)) / fs)
        r = pipe.process(x)
        g_db, red_db, env_db = band_steady(r, band, fs)
        return env_db, red_db

    coarse_env = env_b
    knee_pts = []
    for t_off in KNEE_TARGETS_DB:
        amp = float(np.interp(THRESHOLD_DBFS + t_off, coarse_env, amps_b))
        env_db, red_db = env_red_at(b3, amp)
        knee_pts.append((env_db, red_db))
    knee_pts = np.asarray(knee_pts)
    below = knee_pts[knee_pts[:, 0] < THRESHOLD_DBFS - 0.5]
    above = knee_pts[knee_pts[:, 0] > THRESHOLD_DBFS + 0.5]
    slope_below = float(np.polyfit(below[:, 0], below[:, 1], 1)[0])
    slope_above = float(np.polyfit(above[:, 0], above[:, 1], 1)[0])
    rep.check("C03", "soft knee: reduction slope continuous across threshold",
              KNEE_SLOPE_BELOW[0] <= slope_below <= KNEE_SLOPE_BELOW[1]
              and KNEE_SLOPE_ABOVE[0] <= slope_above <= KNEE_SLOPE_ABOVE[1],
              f"dReduction/dEnv below T: {slope_below:.3f} (window "
              f"{KNEE_SLOPE_BELOW[0]:g}-{KNEE_SLOPE_BELOW[1]:g}, hard knee "
              f"would give 0), above T: {slope_above:.3f} (window "
              f"{KNEE_SLOPE_ABOVE[0]:g}-{KNEE_SLOPE_ABOVE[1]:g}); quadratic "
              f"blend enters at 0 slope, leaves at {1 - 1 / COMP_RATIO:g}")
    rep.metric("knee_slope_below", slope_below)
    rep.metric("knee_slope_above", slope_above)

    # C04: reduction ceiling (eq. 8) - hand value + engaged behaviour
    ceil_level = knee_ceiling_level_db(THRESHOLD_DBFS, KNEE_WIDTH_DB,
                                       COMP_RATIO, MAX_REDUCTION_DB)
    red_hand_60 = float(gain_reduction_db(THRESHOLD_DBFS + 60.0, THRESHOLD_DBFS,
                                          KNEE_WIDTH_DB, COMP_RATIO,
                                          MAX_REDUCTION_DB))
    # the ceiling level must be exactly where the law saturates: full ceiling
    # at L_c, strictly below it half a dB earlier (behavioural, not formula-vs-
    # formula), plus the hand value T + D_max/s for the above-knee engagement
    red_at_ceiling = float(gain_reduction_db(ceil_level, THRESHOLD_DBFS,
                                             KNEE_WIDTH_DB, COMP_RATIO,
                                             MAX_REDUCTION_DB))
    red_below_ceiling = float(gain_reduction_db(ceil_level - 0.5, THRESHOLD_DBFS,
                                                KNEE_WIDTH_DB, COMP_RATIO,
                                                MAX_REDUCTION_DB))
    ceil_hand = THRESHOLD_DBFS + MAX_REDUCTION_DB / (1.0 - 1.0 / COMP_RATIO)
    b6 = n_bands - 1
    _, _, env_hi1 = band_steady(pipe.process(
        1.0 * np.sin(2.0 * np.pi * centers[b6] * np.arange(int(0.8 * fs)) / fs)),
        b6, fs)
    _, _, env_hi2 = band_steady(pipe.process(
        0.9 * np.sin(2.0 * np.pi * centers[b6] * np.arange(int(0.8 * fs)) / fs)),
        b6, fs)
    res_hi1 = pipe.process(
        1.0 * np.sin(2.0 * np.pi * centers[b6] * np.arange(int(0.8 * fs)) / fs))
    res_hi2 = pipe.process(
        0.9 * np.sin(2.0 * np.pi * centers[b6] * np.arange(int(0.8 * fs)) / fs))
    flat_diff = abs(float(np.median(res_hi1.band_reduction_db[b6][int(0.5 * fs):int(0.75 * fs)]))
                    - float(np.median(res_hi2.band_reduction_db[b6][int(0.5 * fs):int(0.75 * fs)])))
    both_ceiling = (float(np.median(res_hi1.band_reduction_db[b6][int(0.5 * fs):int(0.75 * fs)]))
                    >= MAX_REDUCTION_DB - 0.01
                    and float(np.median(res_hi2.band_reduction_db[b6][int(0.5 * fs):int(0.75 * fs)]))
                    >= MAX_REDUCTION_DB - 0.01)
    rep.check("C04", "reduction ceiling: law caps at 18 dB, slope flattens",
              abs(red_hand_60 - MAX_REDUCTION_DB) <= 1e-9
              and abs(ceil_level - ceil_hand) <= 1e-9
              and abs(red_at_ceiling - MAX_REDUCTION_DB) <= 1e-9
              and red_below_ceiling < MAX_REDUCTION_DB - 1e-9
              and both_ceiling and flat_diff <= IO_LAW_TOL_DB,
              f"law: reduction(y=+60) = {red_hand_60:.2f} dB = ceiling; ceiling "
              f"level T + ceil/slope = {ceil_level:.1f} dBFS env (hand "
              f"{ceil_hand:.1f}; reduction {red_at_ceiling:.1f} dB there, "
              f"{red_below_ceiling:.2f} dB half a dB lower); "
              f"band 7 at full scale and 0.9: both pinned at "
              f"{MAX_REDUCTION_DB:g} dB (spread {flat_diff:.3f} dB), status "
              f"{res_hi1.status_name}")
    rep.metric("ceiling_level_dbfs_env", ceil_level)

    # C05: NAL-R prescriptive gains against the published formula
    presc = nal_r_target_gain_db(AUDIOGRAM_DB_HL, centers)
    x_db = 0.05 * float(np.mean([AUDIOGRAM_DB_HL[
        int(np.argmin(np.abs(np.asarray(centers) - f)))]
        for f in NALR_REF_FREQS_HZ]))
    hand = np.asarray([x_db + 0.31 * hl + nalr_k_db(f)
                       for hl, f in zip(AUDIOGRAM_DB_HL, centers)])
    rep.check("C05", "NAL-R prescriptive gains match the published formula",
              bool(np.all(np.abs(presc - hand) <= 1e-9)),
              f"x = 0.05 x mean HL(0.5/1/2 kHz) = {x_db:.2f} dB; gains "
              f"{'/'.join(f'{g:+.2f}' for g in presc)} dB = x + 0.31xHL + k(f), "
              f"k table {'/'.join(f'{k:g}' for k in NALR_K_DB)} dB (250 Hz-6 kHz, "
              f"log-interpolated, clamped outside)")
    rep.metric("nal_r_gain_top_band_db", float(presc[-1]))

    # C06: distortion of a steady tone + inter-band (bass does not pump treble)
    f_tone = centers[4]
    # level chosen mid-ratio-region (well below the reduction ceiling, where
    # the gain trajectory is smooth); at the ceiling boundary the gain rides
    # the LUT cap and the ripple measurement would measure the cap, not THD
    x_tone = 0.05 * np.sin(2.0 * np.pi * f_tone
                           * np.arange(int(0.8 * fs)) / fs)
    res_tone = pipe.process(x_tone, record_bands=True)
    n_win = int(round(400 * fs / f_tone))          # 400 cycles of the tone
    seg = res_tone.band_output[4][int(0.5 * fs):int(0.5 * fs) + n_win]
    spec = np.abs(np.fft.rfft(seg * np.hanning(seg.size)))
    f_bins = np.fft.rfftfreq(seg.size, 1.0 / fs)
    fund = float(spec.max())
    harm = 0.0
    for h in (2, 3, 4, 5):
        idx = int(np.argmin(np.abs(f_bins - h * f_tone)))
        harm += float(spec[max(0, idx - 2):idx + 3].max()) ** 2
    thd = float(np.sqrt(harm) / fund)
    # bass full-scale tone at band-0 centre vs band-6 gain with/without it
    x_bass = 0.7 * np.sin(2.0 * np.pi * centers[0]
                          * np.arange(int(1.2 * fs)) / fs)
    g6_alone = pipe.process(np.zeros(int(1.2 * fs))).band_gain_db[b6][int(1.0 * fs)]
    res_bass = pipe.process(x_bass)
    g6_bass = res_bass.band_gain_db[b6][int(1.0 * fs)]
    shift_db = float(np.max(np.abs(g6_bass - g6_alone)))
    rep.check("C06", "steady tone THD < 1 %; bass does not pump the treble",
              thd <= THD_LIMIT and shift_db <= INTERBAND_SHIFT_DB,
              f"band-5 THD {thd:.4%} (limit {THD_LIMIT:.0%}) on a 0.05 full-scale "
              f"tone; full-scale bass tone shifts band-7 gain by "
              f"{shift_db:.4f} dB (limit {INTERBAND_SHIFT_DB:g}) - bands are "
              f"independent AGC loops")
    rep.metric("band5_thd", thd)
    rep.metric("bass_to_treble_gain_shift_db", shift_db)

    # ================================================================== 4 latency
    rep.section("Latency")
    x_imp = single_impulse(fs, -6.0)
    res_imp = pipe.process(x_imp, record_bands=True)
    k0 = 100
    lat_ms = []
    for b in range(n_bands):
        ob = res_imp.band_output[b]
        pk = int(np.argmax(np.abs(ob[k0:k0 + 1000]))) + k0
        lat_ms.append((pk - k0) / fs * 1e3)
    budget = pipe.latency_budget_ms()
    pre_out = float(np.max(np.abs(res_imp.output[:k0])))
    rep.check("L01", f"total latency bounded ({LATENCY_TARGET_MS:g} ms style target)",
              max(lat_ms) <= budget + LATENCY_SLACK_MS
              and max(lat_ms) <= LATENCY_TARGET_MS and pre_out == 0.0,
              f"per-band impulse-peak latency "
              f"{'/'.join(f'{v:.2f}' for v in lat_ms)} ms; worst {max(lat_ms):.2f} "
              f"<= budget {pipe.max_band_group_delay_ms:.2f} (group delay) + "
              f"{LOOKAHEAD_MS:g} + {LIMITER_LOOKAHEAD_MS:g} (look-aheads) = "
              f"{budget:.2f} ms (+{LATENCY_SLACK_MS:g} slack); zero output "
              f"before the impulse")
    rep.metric("latency_measured_max_ms", max(lat_ms))
    rep.metric("latency_budget_ms", budget)

    # ================================================================== 5 scenes
    rep.section("Scenes: whisper, shout, door slam")
    programme = make_programme(fs, np.random.default_rng(SEED_PROGRAMME))
    res_prg = pipe.process(programme, record_bands=True)
    n_wh = int(3.5 * fs)
    n_sh = int(3.5 * fs)
    slam_start = int(7.0 * fs)
    quiet_start = slam_start + int(0.4 * fs)
    figures["programme"] = (programme, res_prg, n_wh, n_sh, slam_start,
                            quiet_start)

    # D01: whisper - gains sit exactly at the prescription (no compression)
    g_wh = res_prg.band_gain_db[:, int(1.0 * fs):int(3.0 * fs)]
    whisper_dev = float(np.max(np.abs(np.median(g_wh, axis=1)
                                      - presc)))
    in_band_rms = []
    x_hp_prg = sp_signal.sosfilt(pipe.input_hp_sos, programme)
    for b in range(n_bands):
        xb = sp_signal.sosfilt(sections[b], x_hp_prg)
        in_band_rms.append(float(np.sqrt(np.mean(xb[int(1.0 * fs):int(3.0 * fs)] ** 2))))
    out_band_rms = [float(np.sqrt(np.mean(
        res_prg.band_output[b][int(1.0 * fs):int(3.0 * fs)] ** 2)))
        for b in range(n_bands)]
    level_dev = float(np.max(np.abs(20.0 * np.log10(
        np.asarray(out_band_rms) / np.maximum(np.asarray(in_band_rms), 1e-12)
        / 10.0 ** (presc / 20.0)))))
    rep.check("D01", "whisper: prescribed gain, no compression, raised level",
              whisper_dev <= WHISPER_GAIN_TOL_DB and level_dev <= WHISPER_LEVEL_TOL_DB,
              f"median whisper gains within {whisper_dev:.3f} dB of the NAL-R "
              f"targets (tol {WHISPER_GAIN_TOL_DB:g}); output band levels = "
              f"input x prescription within {level_dev:.3f} dB - quiet speech "
              f"raised by up to +{presc[-1]:.1f} dB (top band)")
    rep.metric("whisper_gain_dev_db", whisper_dev)
    rep.metric("whisper_level_dev_db", level_dev)

    # D02: shout - every band reduces, output bounded
    g_sh = res_prg.band_gain_db[:, int(4.0 * fs):int(6.5 * fs)]
    red_sh = presc[:, None] - g_sh
    min_red = float(np.min(np.median(red_sh, axis=1)))
    peak_out = float(np.max(np.abs(res_prg.output[int(3.5 * fs):int(7.0 * fs)])))
    rep.check("D02", "shout: every band reduces, output stays bounded",
              min_red >= SHOUT_MIN_REDUCTION_DB and peak_out <= 1.0,
              f"median per-band reductions "
              f"{'/'.join(f'{v:.1f}' for v in np.median(red_sh, axis=1))} dB "
              f"(min {min_red:.1f} >= {SHOUT_MIN_REDUCTION_DB:g}); peak output "
              f"{peak_out:.3f} (limiter ceiling "
              f"{10 ** (LIMITER_CEILING_DBFS / 20.0):.3f} amplitude)")
    rep.metric("shout_min_reduction_db", min_red)
    rep.metric("shout_peak_output", peak_out)

    # D03: door slam - bounded, clean recovery into the quiet that follows
    peak_slam = float(np.max(np.abs(res_prg.output[slam_start - int(0.05 * fs):
                                                   quiet_start])))
    g_rec = res_prg.band_gain_db[:, quiet_start + int(RECOVERY_WINDOW_S * fs)]
    rec_dev = float(np.max(np.abs(g_rec - presc)))
    g_quiet = res_prg.band_gain_db[:, quiet_start + int(0.6 * fs):
                                   quiet_start + int(1.4 * fs)]
    no_overamp = float(np.max(g_quiet - presc[:, None]))
    rep.check("D03", "door slam: bounded, gain recovers, quiet not over-amplified",
              peak_slam <= 1.0 and rec_dev <= RECOVERY_TOL_DB
              and no_overamp <= WHISPER_LEVEL_TOL_DB,
              f"slam peak output {peak_slam:.3f} (<= 1.0, limiter engaged: "
              f"{res_prg.limiter_engaged}); {RECOVERY_WINDOW_S:g} s after the slam "
              f"every band's gain is within {rec_dev:.2f} dB of the prescription "
              f"(release {RELEASE_MS:g} ms); quiet-segment gain never exceeds "
              f"prescription by more than {no_overamp:.3f} dB (no pumping up "
              f"into the quiet)")
    rep.metric("slam_peak_output", peak_slam)
    rep.metric("slam_recovery_dev_db", rec_dev)

    # ================================================================== 6 edge cases
    rep.section("Edge cases (each: detectable condition + status flag or error)")

    # E01: silence - gain stays at the prescription, never pumps up
    res_sil = pipe.process(np.zeros(int(2.0 * fs)))
    g_sil = res_sil.band_gain_db
    silence_exact = float(np.max(np.abs(g_sil - presc[:, None])))
    # loud -> silence -> tiny dither: gain must not rise above prescription
    x_pump = np.concatenate([
        0.9 * np.sin(2.0 * np.pi * centers[3] * np.arange(int(1.0 * fs)) / fs),
        np.zeros(int(1.0 * fs)),
        0.0003 * np.sin(2.0 * np.pi * centers[3]
                        * np.arange(int(1.0 * fs)) / fs)])
    res_pump = pipe.process(x_pump)
    g_dither = res_pump.band_gain_db[3, int(2.0 * fs):]
    pump_up = float(np.max(g_dither - presc[3]))
    rep.check("E01", "silence: gain stays prescribed, never pumps into noise",
              bool(res_sil.status & Status.SILENCE) and silence_exact <= 1e-9
              and pump_up <= WHISPER_GAIN_TOL_DB,
              f"2 s of digital silence: SILENCE flag, gains within "
              f"{silence_exact:.1e} dB of prescription; after 1 s loud + 1 s "
              f"silence, a -70 dBFS dither finds gain within "
              f"{pump_up:.4f} dB of prescription (no expansion, no pump)")
    rep.metric("silence_gain_dev_db", silence_exact)
    rep.metric("dither_gain_pump_db", pump_up)

    # E02: NaN / Inf / denormal guards in the feedback path (fresh pipelines:
    # the denormal probe needs an envelope state that starts at zero, not one
    # carried over from a previous loud scene)
    x_bad = 0.3 * np.sin(2.0 * np.pi * centers[3]
                         * np.arange(int(0.5 * fs)) / fs)
    x_bad[1000] = np.nan
    x_bad[2000] = np.inf
    res_bad = build_pipeline().process(x_bad)
    finite_bad = bool(np.all(np.isfinite(res_bad.output)))
    x_den = DENORMAL_AMP * np.sin(2.0 * np.pi * 1000.0
                                  * np.arange(int(0.2 * fs)) / fs)
    res_den = build_pipeline().process(x_den)
    finite_den = bool(np.all(np.isfinite(res_den.output)))
    rep.check("E02", "NaN/Inf replaced + flagged; denormals flushed",
              bool(res_bad.status & Status.NONFINITE_INPUT) and res_bad.n_nonfinite == 2
              and finite_bad and bool(res_den.status & Status.DENORMAL_FLUSH)
              and finite_den,
              f"NaN + Inf in one block: {res_bad.n_nonfinite} samples replaced, "
              f"status {res_bad.status_name}, output all-finite: {finite_bad}; "
              f"{DENORMAL_AMP:g}-amplitude tone (~-400 dBFS): "
              f"{res_den.n_denormal_flush} envelope flushes, status "
              f"{res_den.status_name}, output all-finite: {finite_den}")
    rep.metric("denormal_flush_count", res_den.n_denormal_flush)

    # E03: single loud impulse across bands
    res_imp2 = pipe.process(single_impulse(fs, -2.0))
    red_imp = res_imp2.band_reduction_db[:, k0 + pipe.delay_samples]
    bands_reduced = int(np.sum(red_imp > 1.5))
    ceiling_amp = 10.0 ** (LIMITER_CEILING_DBFS / 20.0)
    rep.check("E03", "loud impulse: limiter catches it, output at ceiling",
              res_imp2.limiter_engaged and res_imp2.n_output_guard == 0
              and float(np.max(np.abs(res_imp2.output))) <= ceiling_amp * 1.001
              and bands_reduced >= 3,
              f"status {res_imp2.status_name}; max |out| "
              f"{float(np.max(np.abs(res_imp2.output))):.4f} vs ceiling "
              f"{ceiling_amp:.4f} (hard guard used {res_imp2.n_output_guard}x); "
              f"{bands_reduced}/7 bands reduce > 1.5 dB at the impulse "
              f"({'/'.join(f'{v:.1f}' for v in red_imp)} dB); the +16.6 dB "
              f"top-band prescription would make the peak 3.4 without the "
              f"limiter")
    rep.metric("impulse_peak_output", float(np.max(np.abs(res_imp2.output))))

    # E04: sustained too-loud input - limiter holds the ceiling
    x_loud = speech_shaped_noise(3.0, fs, np.random.default_rng(SEED_SUSTAINED),
                                 100.0)
    res_loud = pipe.process(x_loud)
    tail_peak = float(np.max(np.abs(res_loud.output[int(1.5 * fs):])))
    rep.check("E04", "sustained too-loud: limiter holds the ceiling steady",
              res_loud.limiter_engaged and tail_peak <= ceiling_amp * 1.01
              and res_loud.n_output_guard == 0,
              f"status {res_loud.status_name}; limiter reduction "
              f"{res_loud.limiter_max_reduction_db:.2f} dB; max |out| over the "
              f"last 1.5 s {tail_peak:.4f} vs ceiling {ceiling_amp:.4f}; hard "
              f"guard used {res_loud.n_output_guard}x")
    rep.metric("sustained_tail_peak", tail_peak)
    rep.metric("sustained_limiter_reduction_db", res_loud.limiter_max_reduction_db)

    # E06: no wind-up - the limiter reduction is the same at 1 s and 3 s (the
    # output peak tracks the scene's own 4 Hz syllabic AM, so the comparison
    # runs on the limiter's gain trajectory, not on the signal peak)
    w1 = float(np.median(res_loud.limiter_reduction_db[int(1.0 * fs):int(1.5 * fs)]))
    w3 = float(np.median(res_loud.limiter_reduction_db[int(2.5 * fs):int(3.0 * fs)]))
    windup_db = abs(w3 - w1)
    rep.check("E06", "no wind-up: limiter reduction stable at 1 s and 3 s",
              windup_db <= WINDUP_TOL_DB,
              f"median limiter reduction 1.0-1.5 s {w1:.4f} dB vs 2.5-3.0 s "
              f"{w3:.4f} dB -> {windup_db:.4f} dB drift (tol {WINDUP_TOL_DB:g}); "
              f"the max-hold envelope cannot creep")
    rep.metric("limiter_windup_db", windup_db)

    # E05: DC offset - rejected by the input high-pass, not compressed upon
    t_dc = np.arange(int(0.5 * fs)) / fs
    x_dc = 0.4 + 0.05 * np.sin(2.0 * np.pi * 1000.0 * t_dc)
    res_dc = pipe.process(x_dc)
    dc_out = abs(float(np.mean(res_dc.output)))
    rep.check("E05", "DC offset: rejected by the input HPF",
              dc_out <= DC_RESIDUE_LIMIT
              and not (res_dc.status & Status.CLIPPED_INPUT),
              f"0.4 full-scale DC + 0.05 tone in: output DC residue "
              f"{dc_out:.2e} (limit {DC_RESIDUE_LIMIT:g}); the 80 Hz input "
              f"high-pass keeps the offset out of the AGC entirely")
    rep.metric("dc_output_residue", dc_out)

    # E07: sampling-rate mismatch raises; the design re-derives at 24 kHz
    raised = False
    try:
        pipe.process(np.zeros(int(0.5 * fs)), fs_hz=48000.0)
    except ValueError:
        raised = True
    p24 = pipeline_for_fs(24000.0, CFG)
    _, H24 = sp_signal.sosfreqz(p24.sections[b3], worN=np.array([fc3]), fs=24000.0)
    amp24 = 10.0 ** ((THRESHOLD_DBFS + 20.0) / 20.0) * np.pi / 2.0 \
        / float(np.abs(H24[0]))
    n24 = int(4.0 * 24000)
    on24 = int(0.05 * 24000)
    x24 = np.zeros(n24)
    x24[on24:] = amp24 * np.cos(2.0 * np.pi * fc3 * np.arange(n24 - on24) / 24000)
    res24 = p24.process(x24)
    g24 = res24.band_gain_db[b3]
    pre24 = float(np.mean(g24[on24 - 800:on24 - 10]))
    win24 = g24[on24:on24 + int(1.0 * 24000)]
    ss24 = float(np.mean(win24[int(0.6 * 24000):]))
    span24 = pre24 - ss24
    a10 = on24 + int(np.argmax(win24 <= pre24 - 0.1 * span24))
    a90 = on24 + int(np.argmax(win24 <= pre24 - 0.9 * span24))
    attack24 = (a90 - a10) / 24000.0 * 1e3
    rep.check("E07", "fs mismatch raises; design re-derives rate-independently",
              raised and abs(attack24 - attack_ms) <= 2.0
              and p24.centers_hz[b3] == centers[b3],
              f"48 kHz block into the 16 kHz pipeline: ValueError (never "
              f"silently wrong); same design at 24 kHz: band edges identical, "
              f"attack {attack24:.2f} ms vs {attack_ms:.2f} ms at 16 kHz "
              f"(|diff| <= 2 ms)")
    rep.metric("attack_24k_ms", attack24)

    # E08: input beyond the ADC rails - clamped and flagged, still bounded
    x_clip = amplitude_for_dbfs(dbfs_for_db_spl(CLIP_TONE_DB_SPL)) * np.sin(
        2.0 * np.pi * centers[4] * np.arange(int(0.8 * fs)) / fs)
    res_clip = pipe.process(x_clip)
    rep.check("E08", "input beyond the rails: clamped, flagged, bounded",
              bool(res_clip.status & Status.CLIPPED_INPUT)
              and res_clip.n_clipped >= 1000
              and float(np.max(np.abs(res_clip.output))) <= 1.0,
              f"{CLIP_TONE_DB_SPL:g} dB SPL tone (peak "
              f"{amplitude_for_dbfs(dbfs_for_db_spl(CLIP_TONE_DB_SPL)):.2f} > "
              f"rail {RAIL:g}): {res_clip.n_clipped} samples clamped, status "
              f"{res_clip.status_name}, peak |out| "
              f"{float(np.max(np.abs(res_clip.output))):.4f} <= 1.0")
    rep.metric("clipped_samples", res_clip.n_clipped)

    # ================================================================== 7 validation
    rep.section("Configuration validation and determinism")

    def _bad_rail():
        sanitize_input(np.zeros(3), rail=-1.0)

    def _bad_limiter():
        OutputLimiter(-1.0, 0.0, 2.0, fs)      # release_ms = 0

    invalid_cases = [
        lambda: CompressorConfig(fs_hz=0.0),
        lambda: CompressorConfig(band_edges_hz=(300.0, 150.0)),
        lambda: CompressorConfig(band_edges_hz=(0.0, 300.0)),
        lambda: CompressorConfig(band_edges_hz=(7500.0,)),
        lambda: CompressorConfig(band_edges_hz=(150.0, 150.0)),
        lambda: CompressorConfig(input_hpf_hz=0.0),
        lambda: CompressorConfig(input_hpf_hz=9000.0),
        lambda: CompressorConfig(lookahead_ms=-1.0),
        lambda: CompressorConfig(attack_ms=0.0),
        lambda: CompressorConfig(release_ms=-5.0),
        lambda: CompressorConfig(knee_width_db=-1.0),
        lambda: CompressorConfig(comp_ratio=0.5),
        lambda: CompressorConfig(max_gain_reduction_db=-3.0),
        lambda: CompressorConfig(limiter_ceiling_dbfs=3.0),
        lambda: CompressorConfig(limiter_ceiling_dbfs=-25.0),
        lambda: CompressorConfig(limiter_release_ms=0.0),
        lambda: CompressorConfig(limiter_lookahead_ms=20.0),
        lambda: CompressorConfig(audiogram_db_hl=(20.0, 20.0)),
        lambda: CompressorConfig(audiogram_db_hl=(20.0, 20.0, 25.0, 30.0, 35.0,
                                                  45.0, 130.0)),
        lambda: HearingAidPipeline(CompressorConfig(fs_hz=100.0)),
        lambda: nal_r_target_gain_db((-5.0,) * 7, centers),
        lambda: nal_r_target_gain_db((20.0,) * 7, (0.0,) * 7),
        lambda: nalr_k_db(0.0),
        lambda: gain_reduction_db(0.0, 0.0, 8.0, 0.5, 18.0),
        lambda: knee_ceiling_level_db(0.0, 8.0, 1.0, 18.0),
        lambda: design_edge_pair(9000.0, 16000.0),
        lambda: design_edge_pair(0.0, 16000.0),
        lambda: band_group_delay_s(sections[0], 0.0, fs),
        lambda: _bad_limiter(),
        lambda: pipe.process(np.zeros((10, 2))),
        lambda: pipe.process(np.zeros(16)),
        lambda: AttackReleaseDetector(0.0, 100.0, fs),
        lambda: AttackReleaseDetector(5.0, 100.0, 0.0),
        lambda: lookahead_samples(-1.0, fs),
        lambda: _bad_rail(),
        lambda: validate_edges((150.0,), 100.0),
    ]

    invalid = 0
    for case in invalid_cases:
        try:
            case()
        except ValueError:
            invalid += 1
        except Exception:                                   # noqa: BLE001
            pass
    rep.check("V01", "invalid configurations and parameters rejected",
              invalid == len(invalid_cases),
              f"{invalid}/{len(invalid_cases)} raised ValueError")

    run_a = build_pipeline().process(programme)
    run_b = build_pipeline().process(programme)
    same = np.array_equal(run_a.output, run_b.output) and \
        np.array_equal(run_a.band_gain_db, run_b.band_gain_db)
    rep.check("V02", "same input -> bit-identical output (deterministic DSP)",
              same, "two independent pipeline runs agree bit-for-bit (no RNG "
              "in the DSP path; scenes are seeded outside the design block)")

    # ================================================================== summary
    passed = sum(ok for _, ok in rep.results)
    print(f"\n{passed}/{len(rep.results)} checks passed")
    if make_plots:
        make_all_figures(IMG_DIR, figures, presc)
        print("figures written to docs/img/")
    return rep.results


def make_all_figures(img_dir: Path, figures: dict, presc: np.ndarray):
    """Render the validation figures into docs/img/."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    img_dir.mkdir(parents=True, exist_ok=True)
    fs = FS_CHECK_HZ

    # --- crossover bank: responses + power-sum deviation + group delay
    sections, fgrid, resp, centers, gd_ms, dev = figures["crossover"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4),
                                   constrained_layout=True)
    colors = plt.cm.viridis(np.linspace(0.05, 0.92, len(sections)))
    for b, sos in enumerate(sections):
        ax1.plot(fgrid, resp[b], lw=1.1, color=colors[b],
                 label=f"b{b + 1} {centers[b]:.0f} Hz, gd {gd_ms[b]:.1f} ms")
    for e in BAND_EDGES_HZ:
        ax1.axvline(e, color="0.8", lw=0.6, zorder=0)
    ax1.set_xscale("log")
    ax1.set_ylim(-40, 3)
    ax1.set_xlabel("frequency (Hz)")
    ax1.set_ylabel("band gain (dB)")
    ax1.set_title("7-band Linkwitz-Riley tree (edges -3 dB, 12 dB/oct skirts)")
    ax1.legend(fontsize=6.2, loc="lower left", ncols=2)
    total = np.zeros_like(fgrid)
    for sos in sections:
        _, h = sp_signal.sosfreqz(sos, worN=fgrid, fs=fs)
        total += np.abs(h) ** 2
    ax2.semilogy(fgrid, np.abs(total - 1.0) + 1e-18, lw=1.0, color="#d62728")
    ax2.axhline(POWER_SUM_TOL, color="k", ls="--", lw=0.8,
                label=f"check tolerance {POWER_SUM_TOL:g}")
    ax2.set_xscale("log")
    ax2.set_ylim(1e-17, 1e-7)
    ax2.set_xlabel("frequency (Hz)")
    ax2.set_ylabel("|sum of band powers - 1|")
    ax2.legend(fontsize=7)
    ax2.set_title(f"power sum flatness: max |sum-1| = {dev:.1e} (exactly flat)")
    fig.savefig(img_dir / "crossover_bank.png", dpi=140)
    plt.close(fig)

    # --- envelope dynamics: attack and release of the band-3 gain
    res_burst, g3, onset, off, attack_ms, release_ms, d_att, d_rel = \
        figures["envelope"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2),
                                   constrained_layout=True)
    t_att = (np.arange(-40, 500) + onset) / fs * 1e3
    ax1.plot(t_att, g3[onset - 40:onset + 500], lw=1.1, color="#1f77b4")
    ax1.axhline(g3[onset - 20], color="0.6", ls=":", lw=0.8)
    ax1.axhline(float(np.mean(g3[onset + int(0.6 * fs):onset + int(0.95 * fs)])),
                color="0.6", ls="--", lw=0.8)
    ax1.set_xlabel("time (ms) around burst onset")
    ax1.set_ylabel("band-4 gain (dB)")
    ax1.set_title(f"attack: 10-90 % in {attack_ms:.1f} ms "
                  f"(ln9 x tau = {d_att:.1f} ms)")
    t_rel = (np.arange(-40, 1500) + off) / fs * 1e3
    ax2.plot(t_rel, g3[off - 40:off + 1500], lw=1.1, color="#d62728")
    ax2.axhline(float(np.mean(g3[off + int(1.3 * fs):])), color="0.6", ls=":",
                lw=0.8)
    ax2.set_xlabel("time (ms) after burst offset")
    ax2.set_ylabel("band-4 gain (dB)")
    ax2.set_title(f"release: 10-90 % in {release_ms:.1f} ms "
                  f"(ln9 x tau = {d_rel:.1f} ms), 8.69 dB per tau")
    fig.savefig(img_dir / "envelope_dynamics.png", dpi=140)
    plt.close(fig)

    # --- static I/O curves per band against the designed law
    io = figures["io"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4),
                                   constrained_layout=True)
    grid = np.arange(-70.0, 5.0, 0.25)
    colors = plt.cm.viridis(np.linspace(0.05, 0.92, 7))
    for b in range(7):
        env_b, red_b, meas_b, in_b, _amps = io[b]
        ax1.plot(in_b, meas_b, "o", ms=3.4, color=colors[b])
        ax1.plot(in_b, in_b + presc[b], "-", lw=0.7, color=colors[b], alpha=0.6)
        ax2.plot(grid, gain_reduction_db(grid, THRESHOLD_DBFS, KNEE_WIDTH_DB,
                                         COMP_RATIO, MAX_REDUCTION_DB),
                 lw=0.9, color=colors[b])
        ax2.plot(env_b, red_b, "o", ms=3.2, color=colors[b])
    ax1.plot([], [], "o", ms=4, color="0.3", label="measured I/O per band")
    ax1.plot([], [], "-", lw=0.8, color="0.3", label="prescription (no compression)")
    ax1.set_xlabel("band input rms (dBFS)")
    ax1.set_ylabel("band output rms (dBFS)")
    ax1.legend(fontsize=7)
    ax1.set_title("steady-state I/O per band: quiet raised by the prescription, "
                  "loud bent by the AGC")
    ax2.axvline(THRESHOLD_DBFS, color="0.75", lw=0.7)
    ax2.set_xlabel("band envelope (dBFS)")
    ax2.set_ylabel("gain reduction (dB)")
    ax2.set_title(f"reduction: points = pipeline, lines = designed law "
                  f"(knee {KNEE_WIDTH_DB:g} dB, {COMP_RATIO:g}:1, "
                  f"ceiling {MAX_REDUCTION_DB:g} dB)")
    fig.savefig(img_dir / "static_io_curves.png", dpi=140)
    plt.close(fig)

    # --- programme demo: waveform, per-band gains, limiter
    programme, res_prg, n_wh, n_sh, slam_start, quiet_start = figures["programme"]
    tt = np.arange(programme.size) / fs
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(11, 8),
                                        constrained_layout=True, sharex=True)
    ax1.plot(tt, programme, lw=0.3, color="#7f7f7f", label="input")
    ax1.plot(tt, res_prg.output, lw=0.3, color="#1f77b4", label="output")
    for x0, x1, lab in ((0, n_wh, "whisper 45 dB"), (n_wh, n_wh + n_sh,
                                                     "shout 90 dB"),
                        (slam_start, quiet_start, "slam 98 dB"),
                        (quiet_start, programme.size, "quiet 40 dB")):
        ax1.axvspan(x0 / fs, x1 / fs, color="#1f77b4", alpha=0.05)
        ax1.text((x0 + x1) / 2 / fs, 1.25, lab, ha="center", fontsize=8)
    ax1.set_ylim(-1.6, 1.6)
    ax1.set_ylabel("amplitude")
    ax1.legend(fontsize=7, loc="upper right")
    ax1.set_title("whisper / shout / slam / quiet through the aid (synthetic)")
    for b in range(7):
        ax2.plot(tt, res_prg.band_gain_db[b], lw=0.7,
                 color=plt.cm.viridis(b / 6), label=f"band {b + 1}")
    for b in range(7):
        ax2.axhline(presc[b], color=plt.cm.viridis(b / 6), lw=0.5, ls=":",
                    alpha=0.5)
    ax2.set_ylabel("band gain (dB)")
    ax2.set_title("per-band gain: prescription on quiet (dotted), reduction on "
                  "loud, recovery after the slam")
    ax2.legend(fontsize=6.5, ncols=4, loc="lower left")
    ax3.plot(tt, res_prg.band_gain_db[6] * 0 + 10 **
             (LIMITER_CEILING_DBFS / 20.0), "k--", lw=0.8,
             label="limiter ceiling")
    ax3.plot(tt, np.abs(res_prg.output), lw=0.4, color="#d62728")
    ax3.set_ylim(0, 1.1)
    ax3.set_ylabel("|output|")
    ax3.set_xlabel("time (s)")
    ax3.set_title("output envelope against the limiter ceiling")
    ax3.legend(fontsize=7)
    fig.savefig(img_dir / "programme_demo.png", dpi=140)
    plt.close(fig)

    # --- edge-case gallery
    pipe = build_pipeline()
    centers = band_center_freqs_hz(BAND_EDGES_HZ, fs)
    fig, axes = plt.subplots(2, 3, figsize=(11, 6.4), constrained_layout=True)
    # (a) silence: gain stays prescribed
    res_sil = pipe.process(np.zeros(int(1.0 * fs)))
    axes[0, 0].plot(res_sil.band_gain_db[3][:int(0.3 * fs)], lw=0.8,
                    color="#1f77b4")
    axes[0, 0].axhline(pipe.prescriptive_gain_db[3], color="#d62728", ls="--",
                       lw=0.8)
    axes[0, 0].set_title(f"silence: gain == prescription, status "
                         f"{res_sil.status_name}", fontsize=8)
    # (b) NaN block
    x_bad = 0.3 * np.sin(2.0 * np.pi * 848.5 * np.arange(int(0.5 * fs)) / fs)
    x_bad[1000] = np.nan
    x_bad[2000] = np.inf
    res_bad = pipe.process(x_bad)
    axes[0, 1].plot(np.abs(res_bad.output)[:400], lw=0.6, color="#1f77b4")
    axes[0, 1].set_title(f"NaN+Inf -> replaced, status {res_bad.status_name}",
                         fontsize=8)
    # (c) DC offset
    t_dc = np.arange(int(0.5 * fs)) / fs
    res_dc = pipe.process(0.4 + 0.05 * np.sin(2.0 * np.pi * 1000.0 * t_dc))
    axes[0, 2].plot(t_dc[:4000], res_dc.output[:4000], lw=0.5, color="#1f77b4")
    axes[0, 2].set_title(f"0.4 DC + tone -> rejected, residue "
                         f"{abs(float(np.mean(res_dc.output))):.1e}", fontsize=8)
    # (d) sustained too loud: limiter holds
    x_loud = speech_shaped_noise(3.0, fs, np.random.default_rng(SEED_SUSTAINED),
                                 100.0)
    res_loud = pipe.process(x_loud)
    axes[1, 0].plot(np.arange(res_loud.output.size) / fs,
                    np.abs(res_loud.output), lw=0.4, color="#d62728")
    axes[1, 0].axhline(10 ** (LIMITER_CEILING_DBFS / 20.0), color="k", ls="--",
                       lw=0.8)
    axes[1, 0].set_title(f"100 dB SPL sustained: limiter holds "
                         f"{res_loud.limiter_max_reduction_db:.1f} dB", fontsize=8)
    # (e) impulse
    res_imp = pipe.process(single_impulse(fs, -2.0), record_bands=True)
    n_seg = int(0.03 * fs)
    axes[1, 1].plot(np.arange(n_seg) / fs, res_imp.output[:n_seg], lw=0.7,
                    color="#1f77b4")
    axes[1, 1].set_title(f"single impulse: bounded at "
                         f"{float(np.max(np.abs(res_imp.output))):.3f}, status "
                         f"{res_imp.status_name}", fontsize=8)
    # (f) fs mismatch: text panel
    axes[1, 2].axis("off")
    try:
        pipe.process(np.zeros(int(0.5 * fs)), fs_hz=48000.0)
        msg = "NOT RAISED (bad)"
    except ValueError as exc:
        msg = f"ValueError:\n{exc}"
    axes[1, 2].text(0.05, 0.6, "48 kHz block -> 16 kHz pipeline:\n" + msg,
                    fontsize=7.5, family="monospace", va="top", wrap=True)
    axes[1, 2].set_title("sampling-rate mismatch raises", fontsize=8)
    for ax in axes.ravel():
        ax.tick_params(labelsize=7)
    fig.savefig(img_dir / "edge_cases.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-plot", action="store_true",
                        help="run the checks without rendering figures")
    args = parser.parse_args()
    results = run_checks(make_plots=not args.no_plot)
    sys.exit(0 if all(ok for _, ok in results) else 1)
