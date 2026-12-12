"""Analyzer: configs, calibration, detectors, force supervision, full-recording paths."""

import numpy as np
import pytest
from dataclasses import replace

from emg_fatigue import (
    AnalysisConfig, AnalysisConfig as AC, EmgResult, Faults, Recording, SimConfig, SpectralConfig,
    Status, Subject, analyze, analyze_fatigue, detect_ecg, estimate_snr_db, is_ecg_train,
    metrics, qrs_peaks, sample_subject, synth,
)
from emg_fatigue import filters


def short_recording(seed=8105, pct_mvc=60.0, lam=None, duration_s=12.0, subject=None):
    """A small real contraction for end-to-end analyzer tests (~0.4 s of simulation)."""
    if subject is None:
        subject = sample_subject(np.random.default_rng(8105), pct_mvc=pct_mvc)
    if lam is not None:
        subject = replace(subject, lambda_subj_per_s=lam)
    result = synth.run_contraction(subject, seed=seed, config=SimConfig(duration_s=duration_s))
    return result


@pytest.mark.parametrize("kwargs", [
    dict(fs_hz=600.0),                                            # at or below 2x band edge
    dict(artefact_flag_frac=0.5, artefact_max_frac=0.2),
    dict(snr_flag_db=5.0, snr_min_db=10.0),
    dict(powerline_ratio=1.0),
    dict(min_agree_frac=1.5),
])
def test_analysis_config_validation(kwargs):
    with pytest.raises(ValueError):
        AnalysisConfig(**kwargs)


def test_emg_result_verdict_property():
    assert not EmgResult().has_verdict
    assert EmgResult(fatigue_index_per_s=0.003).has_verdict
    assert not EmgResult(fatigue_index_per_s=float("nan")).has_verdict


def test_calibration_fit_recovers_known_linear_map():
    planted = np.linspace(0.001, 0.01, 8)
    raw = 2.0 * planted + 0.0001
    cal = analyze.FatigueCalibration.fit(raw, planted)
    for r, p in zip(raw, planted):
        assert cal.estimate(r) == pytest.approx(p, abs=1e-9)
    assert cal.slope == pytest.approx(0.5, abs=1e-9)
    with pytest.raises(ValueError):
        analyze.FatigueCalibration(-1.0, 0.0)
    with pytest.raises(ValueError):
        analyze.FatigueCalibration(float("nan"), 0.0)
    with pytest.raises(ValueError):
        analyze.FatigueCalibration.fit(np.ones(3), np.ones(3))    # too few pairs


def test_line_ratio_finds_the_mains_line():
    cfg = AnalysisConfig()
    freqs = np.arange(0.0, 500.0, 1.0)
    flat = np.ones_like(freqs)
    ratio_clean, f_clean = analyze.line_ratio(flat, freqs, cfg)
    assert ratio_clean <= 2.0
    spiked = np.ones_like(freqs)
    spiked[49:52] = 1000.0
    ratio_line, f_line = analyze.line_ratio(spiked, freqs, cfg)
    assert ratio_line > 100.0
    assert f_line == 50.0


def _spike_train(x, times, amp):
    for ts in times:
        i = int(ts * 1000.0)
        x[i:i + 8] += amp * np.hanning(8)
    return x


def test_qrs_detector_and_train_classifier():
    fs = 1000.0
    t = np.arange(0.0, 30.0, 1.0 / fs)
    rng = np.random.default_rng(7)
    quiet = rng.normal(0.0, 5.0, t.size)
    beats = 1.0 + 0.02 * rng.normal(0.0, 1.0, 27)
    x = _spike_train(quiet.copy(), np.cumsum(beats), 600.0)
    peaks = qrs_peaks(x, fs)
    assert peaks.size >= 20
    assert is_ecg_train(peaks, fs, x)
    irregular = _spike_train(quiet.copy(), np.cumsum(rng.uniform(0.3, 1.9, 25)), 600.0)
    assert not is_ecg_train(qrs_peaks(irregular, fs), fs, irregular)
    few = _spike_train(quiet.copy(), np.arange(5.0, 8.0, 0.9), 600.0)
    assert not is_ecg_train(qrs_peaks(few, fs), fs, few)


def test_detect_ecg_end_to_end():
    fs = 1000.0
    t = np.arange(0.0, 30.0, 1.0 / fs)
    rng = np.random.default_rng(8)
    base = rng.normal(0.0, 8.0, t.size)
    assert not detect_ecg(filters.preprocess_channel_uv(base, fs), fs)
    beats = np.cumsum(np.full(26, 1.05))
    ecg = _spike_train(np.zeros_like(t), beats, 1500.0)
    assert detect_ecg(filters.preprocess_channel_uv(base + ecg, fs), fs)


def test_snr_estimator_falls_with_added_noise():
    result = short_recording()
    x_pre = filters.preprocess_channel_uv(result.recording.data_uv[0], 1000.0)
    snr_clean = estimate_snr_db(x_pre, 1000.0)
    snr_noisy = estimate_snr_db(x_pre + np.random.default_rng(9).normal(0.0, 60.0, x_pre.size),
                                1000.0)
    assert snr_clean > 15.0
    assert snr_noisy <= snr_clean - 5.0


def test_force_sag_detection_hand_computed():
    fs = 50.0
    t = np.arange(0.0, 40.0, 1.0 / fs)
    target = 0.5
    steady = np.full(t.size, 0.49)                 # within 85% of target: no sag
    assert not analyze._force_sagged(steady, target, fs)
    short_sag = np.where((t > 20.0) & (t < 22.0), 0.4, 0.49)   # 2 s below the 3 s minimum
    assert not analyze._force_sagged(short_sag, target, fs)
    long_sag = np.where(t > 30.0, 0.3, 0.49)       # 10 s sag: task failure
    assert analyze._force_sagged(long_sag, target, fs)


def test_windows_from_mask_hand_computed():
    """Window 0.512 s, hop 0.256 s at 1 kHz; samples 1000-2000 masked. Windows starting at
    768, 1024, 1280 and 1536 are more than half masked; 512 and 1792 stay usable."""
    cfg = AnalysisConfig()
    mask = np.zeros(4000, dtype=bool)
    mask[1000:2000] = True
    times = (np.arange(13) * 256 + 256) / 1000.0
    usable = analyze._windows_from_mask(mask, times, 1000.0, 0.512, cfg)
    assert list(np.flatnonzero(~usable)) == [3, 4, 5, 6]
    assert usable[2] and usable[7]


def test_analyze_healthy_recording_recovers_the_drift():
    result = short_recording()
    res = analyze_fatigue(result.recording)
    assert res.has_verdict
    assert res.raw_fatigue_index_per_s > 0.0
    assert res.mnf_slope_hz_per_s < 0.0
    assert res.mdf_slope_hz_per_s < 0.0
    assert res.n_usable_channels == 6
    assert not (res.status & (Status.TOO_SHORT | Status.LOW_SNR | Status.DETACHMENT
                              | Status.CHANNEL_DROPOUT | Status.TASK_EXHAUSTED
                              | Status.NO_FINDING | Status.LOW_AGREEMENT))


def test_too_short_recording_withholds():
    result = short_recording(duration_s=6.0)
    res = analyze_fatigue(result.recording)
    assert res.status & Status.TOO_SHORT
    assert not res.has_verdict


def test_force_channel_sag_triggers_task_exhausted():
    result = short_recording(duration_s=12.0)
    rec = result.recording
    doctored = Recording(
        data_uv=rec.data_uv.copy(),
        force_frac=np.where(np.arange(rec.n_samples) > 6000, 0.2, rec.force_frac),
        target_frac=rec.target_frac, fs_hz=rec.fs_hz, duration_s=rec.duration_s,
        channel_offsets_mm=rec.channel_offsets_mm)
    res = analyze_fatigue(doctored)
    assert res.status & Status.TASK_EXHAUSTED
    assert not res.has_verdict


def test_quality_gate_flags_detached_and_dropout_channels():
    result = short_recording()
    data = result.recording.data_uv.copy()
    t = np.arange(data.shape[1]) / 1000.0
    data[2] = synth.detached_channel_uv(t, SimConfig(duration_s=12.0), np.random.default_rng(3))
    res = analyze_fatigue(Recording(data_uv=data, force_frac=result.recording.force_frac,
                                    target_frac=result.recording.target_frac,
                                    fs_hz=1000.0, duration_s=12.0,
                                    channel_offsets_mm=result.recording.channel_offsets_mm))
    assert res.status & Status.DETACHMENT
    assert not (res.status & Status.CHANNEL_DROPOUT)
    assert res.n_usable_channels == 5
    data2 = result.recording.data_uv.copy()
    data2[2] = synth.dropout_channel_uv(t, SimConfig(duration_s=12.0), np.random.default_rng(4))
    res2 = analyze_fatigue(Recording(data_uv=data2, force_frac=result.recording.force_frac,
                                     target_frac=result.recording.target_frac,
                                     fs_hz=1000.0, duration_s=12.0,
                                     channel_offsets_mm=result.recording.channel_offsets_mm))
    assert res2.status & Status.CHANNEL_DROPOUT
    assert not (res2.status & Status.DETACHMENT)
    assert res2.n_usable_channels == 5


def test_low_snr_withholds_the_verdict():
    result = short_recording()
    data = result.recording.data_uv + np.random.default_rng(10).normal(0.0, 90.0,
                                                                       result.recording.data_uv.shape)
    rec = Recording(data_uv=data, force_frac=result.recording.force_frac,
                    target_frac=result.recording.target_frac, fs_hz=1000.0, duration_s=12.0,
                    channel_offsets_mm=result.recording.channel_offsets_mm)
    res = analyze_fatigue(rec)
    assert res.status & Status.LOW_SNR
    assert not res.has_verdict


def test_powerline_flag_with_protected_reading():
    result = short_recording(duration_s=20.0)
    t = np.arange(result.recording.n_samples) / 1000.0
    data = result.recording.data_uv + 300.0 * np.sin(2 * np.pi * 50.0 * t + 0.7)
    rec = Recording(data_uv=data, force_frac=result.recording.force_frac,
                    target_frac=result.recording.target_frac, fs_hz=1000.0, duration_s=20.0,
                    channel_offsets_mm=result.recording.channel_offsets_mm)
    res = analyze_fatigue(rec)
    assert res.status & Status.POWERLINE
    assert res.has_verdict


def test_disagreeing_channels_withhold_via_agreement():
    result_hi = short_recording(seed=8205, lam=0.012)
    result_lo = short_recording(seed=8206, lam=0.0)
    rec = result_hi.recording
    spliced = Recording(
        data_uv=np.concatenate([result_hi.recording.data_uv[:3],
                                result_lo.recording.data_uv[3:]]),
        force_frac=rec.force_frac, target_frac=rec.target_frac, fs_hz=rec.fs_hz,
        duration_s=rec.duration_s, channel_offsets_mm=rec.channel_offsets_mm)
    res = analyze_fatigue(spliced)
    assert res.status & Status.LOW_AGREEMENT
    assert not res.has_verdict


def test_config_sample_rate_must_match_recording():
    result = short_recording(duration_s=6.0)
    with pytest.raises(ValueError):
        analyze_fatigue(result.recording, AnalysisConfig(fs_hz=500.0))
