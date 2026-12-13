"""Filter network: Butterworth selectivity against the closed-form prototype,
notch surgery, group delay, causality, mains detector, low-pass helpers."""

import numpy as np
import pytest
from scipy import signal as sp_signal

from eeg_alpha import filters
from eeg_alpha import (design_alpha_sos, design_blink_lp_sos, design_drift_lp_sos,
                       design_notch_sos, design_theta_sos, group_delay_s,
                       mains_line_ratio, response_db, rolloff_db_per_octave)

FS = 250.0


def _bandpass_gain_db(f_hz, fs_hz=FS):
    """Equation (13) by hand: order-8 Butterworth band-pass 8-12 Hz,
    |H(f)|^2 = 1 / (1 + [ (f^2 - f0^2) / (f x BW) ]^16), f0^2 = 8 x 12 = 96, BW = 4."""
    x = (f_hz * f_hz - 96.0) / (f_hz * 4.0)
    return -10.0 * np.log10(1.0 + abs(x) ** 16)


def test_alpha_bandpass_matches_closed_form_butterworth():
    """scipy's digital band-pass must agree with the analytic prototype of
    equation (13) (hand-evaluated), within the bilinear warping error."""
    sos = design_alpha_sos(FS)
    probe = np.array([6.5, 7.0, 8.0, 10.0, 12.0, 13.9, 15.0])
    measured = response_db(sos, probe, FS)
    for f, m in zip(probe, measured):
        assert m == pytest.approx(_bandpass_gain_db(f), abs=0.5), f"{f} Hz"
    # exact hand values at the two stopband probes and the centre
    assert measured[0] == pytest.approx(-50.5, abs=1.0)     # 6.5 Hz (theta side)
    assert measured[5] == pytest.approx(-38.8, abs=1.0)     # 13.9 Hz (beta side)
    assert abs(measured[3]) <= 0.1                          # 10 Hz centre: 0 dB
    # 3 dB at both corners: x = 1 exactly at f = 8 and 12 -> -3.0103 dB
    assert measured[2] == pytest.approx(-3.0103, abs=0.05)
    assert measured[4] == pytest.approx(-3.0103, abs=0.05)


def test_alpha_bandpass_selectivity_limits_match_main_s01():
    """The same numeric limits main.py's S01 pins, asserted independently."""
    sos = design_alpha_sos(FS)
    resp = {f: float(v) for f, v in
            zip((6.5, 10.0, 12.0, 13.9), response_db(sos, np.array([6.5, 10.0, 12.0,
                                                                    13.9]), FS))}
    assert resp[10.0] >= -1.0
    assert resp[12.0] >= -4.0
    assert resp[6.5] <= -30.0
    assert resp[13.9] <= -30.0
    assert rolloff_db_per_octave(sos, 12.0, 24.0, FS) >= 18.0


def test_rolloff_db_per_octave_hand_systems():
    """Roll-off contract on systems whose answer is known by hand: a unity SOS
    has 0 dB/octave; a 1st-order low-pass falls 20 dB/decade = 3.98 dB between
    fc and 2fc (analog |H|^2 = 1/(1+(f/fc)^2), digital match to ~0.1 dB)."""
    unity = np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]])
    assert rolloff_db_per_octave(unity, 10.0, 20.0, FS) == pytest.approx(0.0, abs=1e-12)
    first_order = sp_signal.butter(1, 10.0, btype="lowpass", fs=FS, output="sos")
    r = rolloff_db_per_octave(first_order, 10.0, 20.0, FS)
    assert 3.0 <= r <= 5.0
    with pytest.raises(ValueError):
        rolloff_db_per_octave(unity, 20.0, 20.0, FS)     # need f_inside < f_outside
    with pytest.raises(ValueError):
        rolloff_db_per_octave(unity, 10.0, 200.0, FS)    # above Nyquist


def test_group_delay_hand_systems_and_alpha():
    """Group delay of z^-1 is exactly one sample; a unity section has none; the
    alpha band-pass costs ~0.4 s at 10 Hz (the latency budget's first term)."""
    unity = np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]])
    assert group_delay_s(unity, np.array([10.0]), FS)[0] == pytest.approx(0.0,
                                                                         abs=1e-12)
    delay1 = np.array([[0.0, 1.0, 0.0, 1.0, 0.0, 0.0]])   # z^-1
    assert group_delay_s(delay1, np.array([10.0]), FS)[0] == pytest.approx(1.0 / FS,
                                                                          abs=1e-9)
    tau = float(group_delay_s(design_alpha_sos(FS), np.array([10.0]), FS)[0])
    assert 0.3 <= tau <= 0.6
    with pytest.raises(ValueError):
        group_delay_s(unity, np.array([0.0]), FS)         # DC not allowed
    with pytest.raises(ValueError):
        group_delay_s(unity, np.array([FS / 2.0]), FS)    # Nyquist not allowed


def test_notch_sos_surgical():
    sos = design_notch_sos(FS)
    resp = {f: float(v) for f, v in
            zip((10.0, 50.0, 60.0), response_db(sos, np.array([10.0, 50.0, 60.0]), FS))}
    assert resp[10.0] >= -0.5
    assert resp[50.0] <= -40.0
    assert resp[60.0] <= -40.0
    with pytest.raises(ValueError):
        design_notch_sos(FS, (130.0,))                    # above Nyquist


def test_auxiliary_lowpasses():
    theta = design_theta_sos(FS)
    blink = design_blink_lp_sos(FS)
    drift = design_drift_lp_sos(FS)
    assert float(response_db(theta, np.array([5.0]), FS)[0]) >= -1.0
    assert float(response_db(theta, np.array([10.0]), FS)[0]) <= -20.0
    assert float(response_db(blink, np.array([2.0]), FS)[0]) >= -1.0
    assert float(response_db(blink, np.array([8.0]), FS)[0]) <= -10.0
    assert float(response_db(drift, np.array([0.25]), FS)[0]) >= -1.0
    assert float(response_db(drift, np.array([2.0]), FS)[0]) <= -20.0
    with pytest.raises(ValueError):
        design_alpha_sos(20.0)                            # Nyquist 10 < band edge 12
    with pytest.raises(ValueError):
        design_alpha_sos(24.0)                            # fs <= 2 x 12 Hz
    with pytest.raises(ValueError):
        filters.design_lowpass_sos(FS / 2.0, 2, FS)       # cutoff at Nyquist


def test_streaming_equals_batch_and_causal_impulse():
    """S02's contract on constructed data: blockwise sosfilt with carried state is
    bit-identical to one batch call, and nothing comes out before the input."""
    rng = np.random.default_rng(7)
    x = rng.normal(0.0, 10.0, (3000, 10))
    sos = design_alpha_sos(FS)
    y_batch = sp_signal.sosfilt(sos, x, axis=0)
    zi = np.zeros((sos.shape[0], 2, 10))
    blocks = []
    for start in range(0, 3000, 32):
        y_b, zi = sp_signal.sosfilt(sos, x[start:start + 32], axis=0, zi=zi)
        blocks.append(y_b)
    assert np.array_equal(y_batch, np.vstack(blocks))
    impulse = np.zeros(500)
    impulse[100] = 1.0
    y_imp = sp_signal.sosfilt(sos, impulse)
    assert float(np.max(np.abs(y_imp[:100]))) == 0.0
    assert float(np.max(np.abs(y_imp[100:110]))) > 0.0


def test_apply_causal_carries_state():
    sos = design_alpha_sos(FS)
    rng = np.random.default_rng(11)
    x = rng.normal(0.0, 5.0, 1000)
    whole = filters.apply_causal(sos, x, None)[0]
    z0 = np.zeros((sos.shape[0], 2))                      # 1-D state: (sections, 2)
    part1, z1 = filters.apply_causal(sos, x[:400], z0)
    part2, _z2 = filters.apply_causal(sos, x[400:], z1)
    assert np.array_equal(whole, np.concatenate([part1, part2]))
    assert filters.apply_causal(sos, x, None)[1] is None


def test_mains_line_ratio_clean_vs_tone():
    """A white-noise floor sits near ratio 1 (local flank normalisation); a 250 uV
    line tone rides orders of magnitude above its flanks."""
    rng = np.random.default_rng(3)
    fs = FS
    t = np.arange(8 * int(fs)) / fs
    clean = rng.normal(0.0, 15.0, t.size)
    assert mains_line_ratio(clean, fs) < 3.0
    for f_line in (50.0, 60.0):
        with_tone = clean + 250.0 * np.sin(2.0 * np.pi * f_line * t)
        assert mains_line_ratio(with_tone, fs) > 100.0
    with pytest.raises(ValueError):
        mains_line_ratio(clean[:int(fs)], fs)             # needs >= 2 s
