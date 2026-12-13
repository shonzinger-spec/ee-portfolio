"""Synthetic EEG generator: reproducibility, ADC quantisation, 1/f background,
band waveforms, faults (mains, dead, rails, pop, blink storm) and validation."""

import numpy as np
import pytest
from scipy import signal as sp_signal

from eeg_alpha import (ADC_STEP_UV, CHANNEL_LABELS, FS_HZ, FULL_SCALE_UV, Faults,
                       Recording, background_noise_uv, blink_indicator,
                       contamination_fraction, design_blink_lp_sos,
                       generate_session, mains_line_ratio, sample_subject)
from eeg_alpha.synth import slow_amplitude_modulation, unit_rms_band_wave
from dataclasses import replace

FS = 250.0


def _subject(seed=1, **kw):
    return replace(sample_subject(np.random.default_rng(seed)), **kw)


def test_same_seed_reproduces_bit_for_bit_new_seed_differs():
    s = _subject()
    a = generate_session(s, 8.0, 123)
    b = generate_session(s, 8.0, 123)
    c = generate_session(s, 8.0, 124)
    assert np.array_equal(a.data_uv, b.data_uv)
    assert not np.array_equal(a.data_uv, c.data_uv)


def test_recording_shape_labels_quantisation():
    rec = generate_session(_subject(), 10.0, 5)
    assert isinstance(rec, Recording)
    assert rec.data_uv.shape == (2500, 10)
    assert rec.fs_hz == FS_HZ and rec.duration_s == 10.0
    assert rec.channel_labels == CHANNEL_LABELS
    assert rec.n_samples == 2500 and rec.n_channels == 10
    # ADC: every sample is an exact multiple of the 0.1 uV step, inside the rails
    steps = rec.data_uv / ADC_STEP_UV
    assert float(np.max(np.abs(steps - np.round(steps)))) < 1e-6
    assert float(np.max(np.abs(rec.data_uv))) <= FULL_SCALE_UV
    # ground truth only has the two behavioural states
    assert set(np.unique(rec.true_state)) <= {0, 1}


def test_background_noise_rms_and_slope():
    bg = background_noise_uv(np.random.default_rng(9), 30 * 250, 250.0, 6.0)
    rms = float(np.sqrt(np.mean(bg ** 2)))
    assert rms == pytest.approx(6.0, rel=1e-9)            # renormalised to rms_uv
    freqs, psd = sp_signal.welch(bg, fs=250.0, nperseg=int(8 * 250))
    sel = (freqs >= 1.0) & (freqs <= 40.0)
    slope = float(np.polyfit(np.log(freqs[sel]), np.log(psd[sel]), 1)[0])
    assert -1.35 <= slope <= -0.65                        # 1/f: ideal -1
    zeros = background_noise_uv(np.random.default_rng(9), 100, 250.0, 0.0)
    assert not np.any(np.isnan(zeros))


def test_band_wave_unit_rms_and_amplitude_modulation_bounds():
    rng = np.random.default_rng(4)
    t = np.arange(30 * 250) / 250.0
    wave = unit_rms_band_wave(rng, t, (8.6, 11.4))
    assert float(np.sqrt(np.mean(wave ** 2))) == pytest.approx(1.0, abs=1e-9)
    s = slow_amplitude_modulation(np.random.default_rng(5), t, 0.35)
    # the modulator is a unit-RMS 3-sine sum; its peak/RMS stays below 3, so the
    # amplitude factor stays inside 1 +- 3 x depth (measured extremes ~0.67x depth)
    assert float(np.min(s)) >= 1.0 - 3.0 * 0.35
    assert float(np.max(s)) <= 1.0 + 3.0 * 0.35
    assert float(np.mean(s)) == pytest.approx(1.0, abs=0.05)


def test_mains_fault_detected_in_raw_and_absent_clean():
    s = _subject()
    t_on = 20.0
    clean = generate_session(s, t_on, 31)
    dirty = generate_session(s, t_on, 31, faults=Faults(line_freq_hz=60.0,
                                                        line_amp_uv=250.0))
    r_clean = max(mains_line_ratio(clean.data_uv[2000:4500, c], FS)
                  for c in range(2, 10))
    r_dirty = max(mains_line_ratio(dirty.data_uv[2000:4500, c], FS)
                  for c in range(2, 10))
    assert r_clean < 3.0
    assert r_dirty > 100.0


def test_dead_channel_is_flat_others_live():
    rec = generate_session(_subject(), 20.0, 32,
                           faults=Faults(dead_channels=(5,)))
    stds = np.std(rec.data_uv, axis=0)
    assert stds[5] < 0.15                                 # 2 % residual of ~1.5 uV
    assert np.all(stds[[c for c in range(10) if c != 5]] > 0.5)


def test_saturation_pins_rails_from_start():
    rec = generate_session(_subject(), 15.0, 33,
                           faults=Faults(saturate_channels=(8,), saturate_from_s=10.0))
    after = rec.data_uv[int(10.5 * FS):, 8]
    # rails are pinned before the (small) sensor noise, then clipped: every
    # sample sits within the 0.98 rail edge of equation (22)
    assert np.all(np.abs(after) >= 0.98 * FULL_SCALE_UV)
    before = rec.data_uv[:int(9.0 * FS), 8]
    assert not np.all(np.abs(before) >= 0.98 * FULL_SCALE_UV)


def test_pop_step_present_only_on_popped_channel():
    rec = generate_session(_subject(), 20.0, 34,
                           faults=Faults(pop_channels=(4,), pop_times_s=(12.5,),
                                         pop_amp_uv=1500.0))
    i0 = int(12.5 * FS)
    jumps = np.max(np.abs(np.diff(rec.data_uv[i0 - 20:i0 + 40], axis=0)), axis=0)
    assert jumps[4] > 1200.0
    assert np.all(jumps[[c for c in range(10) if c != 4]] < 300.0)


def test_blink_storm_raises_frontal_contamination():
    quiet_sub = _subject(35, blink_rate_per_min=0.0, slow_eye_amp_uv=0.0)
    storm_sub = _subject(35, blink_rate_per_min=60.0, blink_amplitude_uv=200.0,
                         slow_eye_amp_uv=0.0)
    sos = design_blink_lp_sos(FS)
    def frontal_frac(rec):
        env = sp_signal.sosfilt(sos, rec.data_uv[:, 0])
        return contamination_fraction(blink_indicator(env))
    quiet = frontal_frac(generate_session(quiet_sub, 30.0, 36))
    storm = frontal_frac(generate_session(
        storm_sub, 30.0, 36, faults=Faults(blink_rate_mult=6.0)))
    assert quiet == 0.0
    assert storm > 0.25                                   # above BLINK_MAX_FRAC


def test_drowsy_session_swings_theta_over_alpha():
    """Drowsiness multiplies theta x3.4 and alpha x0.35: the F3 theta-core /
    alpha-core PSD ratio must rise by more than 10x (hand expectation ~94x)."""
    s = _subject(36)
    normal = generate_session(s, 20.0, 37)
    drowsy = generate_session(s, 20.0, 37, drowsy=True)

    def band_power(x, lo, hi):
        freqs, psd = sp_signal.welch(x, fs=FS, nperseg=int(8 * FS))
        sel = (freqs >= lo) & (freqs <= hi)
        return float(np.trapezoid(psd[sel], freqs[sel]))
    def ratio(rec):
        f3 = rec.data_uv[:, CHANNEL_LABELS.index("F3")]
        return band_power(f3, 4.6, 7.4) / band_power(f3, 8.6, 11.4)
    assert ratio(drowsy) > 10.0 * ratio(normal)


def test_faults_and_session_validation():
    bad_faults = [
        dict(line_freq_hz=55.0, line_amp_uv=100.0),       # not a mains standard
        dict(line_amp_uv=100.0),                          # amplitude without a line
        dict(line_freq_hz=50.0),                          # line without amplitude
        dict(pop_channels=(1,)),                          # times missing
        dict(pop_times_s=(1.0,)),                         # channels missing
        dict(pop_channels=(1,), pop_times_s=(1.0,)),      # amplitude missing
        dict(noise_scale=0.0),
        dict(drift_start_s=-1.0),
        dict(dead_channels=(10,)),                        # index out of range
        dict(blink_rate_mult=-1.0),
    ]
    for kwargs in bad_faults:
        with pytest.raises(ValueError):
            Faults(**kwargs)
    s = _subject()
    with pytest.raises(ValueError):
        generate_session(s, 1.0, 1)                       # below 2 s
    with pytest.raises(ValueError):
        generate_session(s, 700.0, 1)                     # above 600 s
    with pytest.raises(ValueError):
        generate_session(s, 10.0, 1, fs_hz=100.0)         # below 125 Hz
