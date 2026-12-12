"""Envelope, MOA, ratio crossings, binning, fit, condition logic."""

import numpy as np
import pytest

from nibp_sim import analyze
from nibp_sim.analyze import (CharacteristicRatios, NibpResult, Status, apply_characteristic_ratios,
                              beat_intervals_s, find_moa, fit_characteristic_ratios,
                              irregularity_index, measure_deflation, occlusion_insufficient,
                              pressure_bin_envelope, ratio_crossings)

FS = 50.0


def gaussian_envelope(p, peak_p=95.3, moa=2.0, width=26.0):
    return moa * np.exp(-0.5 * ((p - peak_p) / width) ** 2)


def test_find_moa_locates_the_peak_with_sub_bin_refinement():
    p = np.arange(30.0, 200.0, 1.0)
    a = gaussian_envelope(p, peak_p=95.3)
    peak_p, moa, imax = find_moa(p, a)
    assert imax == int(np.argmax(a))
    assert peak_p == pytest.approx(95.3, abs=0.25)
    assert moa == pytest.approx(2.0, rel=0.02)
    with pytest.raises(ValueError):
        find_moa(np.empty(0), np.empty(0))
    with pytest.raises(ValueError):
        find_moa(np.arange(10.0), np.full(10, np.nan))


def test_ratio_crossings_read_fractions_of_the_peak():
    p = np.arange(30.0, 200.0, 1.0)
    a = gaussian_envelope(p, peak_p=95.3, moa=2.0)
    imax = int(np.argmax(a))
    sbp_x, dbp_x = ratio_crossings(p, a, imax, 0.55, 0.85)
    sbp_true = 95.3 + 26.0 * np.sqrt(2.0 * np.log(1.0 / 0.55))
    dbp_true = 95.3 - 26.0 * np.sqrt(2.0 * np.log(1.0 / 0.85))
    assert sbp_x == pytest.approx(sbp_true, abs=0.5)
    assert dbp_x == pytest.approx(dbp_true, abs=0.5)
    sbp_missing, _ = ratio_crossings(p, a, imax, 1.5, 0.85)   # 1.5 x MOA is never reached
    assert np.isnan(sbp_missing)


def test_apply_characteristic_ratios_adds_the_map_offset():
    p = np.arange(30.0, 200.0, 1.0)
    a = gaussian_envelope(p, peak_p=95.3, moa=2.0)
    sbp, map_est, dbp, peak_p, moa, imax = apply_characteristic_ratios(
        p, a, CharacteristicRatios(0.55, 0.85, 1.7))
    assert map_est == pytest.approx(peak_p + 1.7)
    assert (peak_p, moa, imax) == find_moa(p, a)


def test_bin_envelope_takes_robust_bin_medians():
    rng = np.random.default_rng(21)
    p = rng.uniform(30.0, 160.0, 1500)
    a = 0.01 * p + rng.normal(0.0, 0.01, p.size)   # linear profile + noise
    centers, binned, filled = pressure_bin_envelope(a, p, p_lo_mmhg=30.0, p_hi_mmhg=160.0)
    trusted = np.isfinite(binned)
    assert trusted.mean() > 0.9
    assert not filled.any()
    assert np.all(np.abs(binned[trusted] - 0.01 * centers[trusted]) < 0.05)
    with pytest.raises(ValueError):
        pressure_bin_envelope(np.ones(10), np.ones(11))


def test_bin_envelope_fills_narrow_gaps_and_nans_wide_ones():
    p = np.concatenate([np.arange(30.0, 88.0, 0.2), np.arange(99.0, 160.0, 0.2)])
    a = gaussian_envelope(p, peak_p=95.0, moa=1.5)     # masked stretch 88-99 mmHg
    centers, binned, filled = pressure_bin_envelope(a, p, p_lo_mmhg=30.0, p_hi_mmhg=160.0)
    gap = (centers > 89.0) & (centers < 98.0)
    assert filled[gap].all()                            # 11 mmHg gap: below BIN_FILL_MAX_GAP
    assert np.isfinite(binned[gap]).all()

    p_wide = np.concatenate([np.arange(30.0, 68.0, 0.2), np.arange(120.0, 160.0, 0.2)])
    a_wide = gaussian_envelope(p_wide, peak_p=95.0, moa=1.5)
    centers_w, binned_w, _ = pressure_bin_envelope(a_wide, p_wide, p_lo_mmhg=30.0, p_hi_mmhg=160.0)
    wide = (centers_w > 80.0) & (centers_w < 108.0)     # 52 mmHg gap: interior must stay NaN
    assert np.isnan(binned_w[wide]).all()


def test_irregularity_index_flags_ectopy_only():
    regular = np.full(40, 0.833)
    assert irregularity_index(regular) == pytest.approx(0.0)
    ectopic = np.full(40, 0.833)
    ectopic[2::3] = 0.833 * 0.62                        # premature beat every third
    assert irregularity_index(ectopic) > analyze.ARRHYTHMIA_INDEX_LIMIT
    assert irregularity_index(np.empty(0)) == 0.0


def test_beat_intervals_on_a_synthetic_beat_train():
    fs = 50.0
    t = np.arange(0.0, 30.0, 1.0 / fs)
    rr = 0.833
    ac = np.zeros_like(t)
    for k in range(int(30.0 / rr)):
        ac += np.exp(-0.5 * ((t - k * rr - 0.1) / 0.05) ** 2)
    env = np.full_like(t, 1.0)
    pressure = np.full_like(t, 100.0)
    intervals = beat_intervals_s(ac, env, pressure, fs, peak_pressure_mmhg=100.0)
    assert intervals.size >= 30
    assert float(np.mean(intervals)) == pytest.approx(rr, abs=0.05)
    assert float(np.std(intervals)) < 0.05


@pytest.mark.parametrize("kwargs", [
    dict(ratio_sbp=1.5),
    dict(map_offset_mmhg=50.0),
])
def test_characteristic_ratios_validation(kwargs):
    with pytest.raises(ValueError):
        CharacteristicRatios(**kwargs)


def test_fit_recovers_the_ratios_of_a_known_envelope_model():
    """Envelopes are Gaussians whose crossings correspond to R_SBP 0.52 / R_DBP 0.88 exactly."""
    rng = np.random.default_rng(31)
    r_sbp, r_dbp = 0.52, 0.88
    s_sbp = np.sqrt(2.0 * np.log(1.0 / r_sbp))
    s_dbp = np.sqrt(2.0 * np.log(1.0 / r_dbp))
    width, grid = 24.0, np.arange(28.0, 200.0, 1.0)
    results, sbp_true, dbp_true = [], [], []
    for _ in range(8):
        map_true = float(rng.uniform(85.0, 115.0))
        a = 1.2 * np.exp(-0.5 * ((grid - map_true) / width) ** 2)
        res = NibpResult()
        res.bin_pressure_mmhg, res.bin_envelope_mmhg = grid.copy(), a
        results.append(res)
        sbp_true.append(map_true + width * s_sbp)
        dbp_true.append(map_true - width * s_dbp)
    ratios, fit_rms = fit_characteristic_ratios(results, np.array(sbp_true), np.array(dbp_true))
    assert ratios.ratio_sbp == pytest.approx(r_sbp, abs=0.02)
    assert ratios.ratio_dbp == pytest.approx(r_dbp, abs=0.02)
    # the fit's MAP truth is dbp + (sbp - dbp)/3 of the constructed values, so the offset
    # that centres the Gaussian peaks on it is width * (s_sbp - 2 s_dbp) / 3
    assert ratios.map_offset_mmhg == pytest.approx(width * (s_sbp - 2.0 * s_dbp) / 3.0, abs=0.2)
    assert fit_rms < 1.0


def test_fit_needs_at_least_five_subjects():
    grid = np.arange(30.0, 200.0, 1.0)
    results = []
    for map_true in (90.0, 100.0, 110.0, 120.0):
        res = NibpResult()
        res.bin_pressure_mmhg, res.bin_envelope_mmhg = grid, gaussian_envelope(grid, map_true)
        results.append(res)
    with pytest.raises(ValueError):
        fit_characteristic_ratios(results, np.array([1.0] * 4), np.array([1.0] * 4))


def _fake_deflation(envelope_fn, pressure_fn, n=400):
    """A synthetic deflation segment: pressure falls 150 -> 102 over 16 s (3 mmHg/s)."""
    t = np.arange(n) / FS
    pressure = pressure_fn(t)
    envelope = envelope_fn(t)
    mask = np.ones(n, dtype=bool)
    return envelope, pressure, mask


def test_measure_deflation_withholds_impossible_measurements():
    """A segment too short to analyse is NO_FINDING; a flat tiny envelope is WEAK_PULSE."""
    envelope, pressure, _ = _fake_deflation(lambda t: np.full_like(t, 1.0),
                                            lambda t: 150.0 - 3.0 * t, n=20)
    result = measure_deflation(envelope, pressure, FS, np.ones(20, dtype=bool),
                               CharacteristicRatios())
    assert result.status & Status.NO_FINDING
    assert not result.has_reading

    envelope, pressure, mask = _fake_deflation(lambda t: np.full_like(t, 0.10),
                                               lambda t: 150.0 - 3.0 * t)
    result = measure_deflation(envelope, pressure, FS, mask, CharacteristicRatios())
    assert result.status & Status.WEAK_PULSE
    assert not result.has_reading


def test_measure_deflation_motion_dominated_shows_nothing():
    def pressure(t):
        return 150.0 - 3.0 * t + 20.0 * np.sin(2 * np.pi * 2.0 * t)
    envelope, pressure_v, mask = _fake_deflation(lambda t: np.full_like(t, 1.0), pressure)
    result = measure_deflation(envelope, pressure_v, FS, mask, CharacteristicRatios())
    assert result.status & Status.MOTION
    assert not result.has_reading


def test_occlusion_insufficient_skips_motion_and_empty_windows():
    n = int(4.0 * FS)
    t = np.arange(n) / FS
    pressure = 160.0 - 0.5 * t
    mask = np.ones(n, dtype=bool)
    assert occlusion_insufficient(np.full(n, 1.0), pressure, FS, mask)
    assert not occlusion_insufficient(np.full(n, 0.05), pressure, FS, mask)
    early_motion = np.zeros(n, dtype=bool)
    early_motion[:int(1.0 * FS)] = True          # 25 % of the 2 s early window excluded
    assert not occlusion_insufficient(np.full(n, 1.0), pressure, FS, mask, early_motion)
    assert not occlusion_insufficient(np.empty(0), np.empty(0), FS, np.empty(0, dtype=bool))


def test_status_flags_combine_and_has_reading_gates_on_nan():
    combined = Status.MOTION | Status.ARRHYTHMIA
    assert int(combined) == 6
    assert combined != Status.OK
    result = NibpResult(sbp_mmhg=120.0, map_mmhg=90.0, dbp_mmhg=80.0)
    assert result.has_reading
    assert not NibpResult(sbp_mmhg=float("nan")).has_reading
