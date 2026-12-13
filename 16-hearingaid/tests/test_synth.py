"""Synthetic scenes: dBFS <-> dB SPL mapping, the one-pole speech tilt,
tone-burst geometry and level, impulses, the wide burst, and the whisper /
shout / slam programme's segment levels."""

import numpy as np
import pytest

from hearing_dsp import (
    DBFS_TO_DB_SPL, amplitude_for_dbfs, dbfs_for_db_spl, make_programme,
    one_pole_lp_coeff, single_impulse, speech_shaped_noise, tone_burst,
    wide_burst,
)

FS = 16000.0


def test_amplitude_dbfs_hand():
    """0 dBFS is full scale, -6 dBFS is 10^-0.3 = 0.5011872, +20 dBFS is 10x,
    -20 dBFS is 0.1 - the level mapping the scenes are calibrated with."""
    for dbfs, want in ((0.0, 1.0), (-6.0, 0.5011872), (20.0, 10.0),
                       (-20.0, 0.1)):
        assert amplitude_for_dbfs(dbfs) == pytest.approx(want, abs=1e-6)


def test_dbfs_spl_mapping_hand():
    """The synthetic calibration 0 dBFS <-> 100 dB SPL is a pure offset:
    45 dB SPL -> -55 dBFS, 98 -> -2, 100 -> 0; round trip returns the input."""
    assert DBFS_TO_DB_SPL == 100.0
    for spl, want in ((45.0, -55.0), (98.0, -2.0), (100.0, 0.0)):
        assert dbfs_for_db_spl(spl) == want
        assert dbfs_for_db_spl(spl) + 100.0 == spl


def test_one_pole_lp_coeff_hand():
    """a = exp(-2 pi fc / fs): at 800 Hz / 16 kHz, exp(-pi/10) = 0.7304027;
    at 1200 Hz, exp(-0.075 x 2 pi) = 0.6241726. Tolerances reject the linear
    approximation 1 - 2 pi fc / fs (0.6858 at 800 Hz)."""
    assert one_pole_lp_coeff(800.0, FS) == pytest.approx(0.7304027, abs=1e-6)
    assert one_pole_lp_coeff(1200.0, FS) == pytest.approx(0.6242284, abs=1e-6)


def test_one_pole_lp_coeff_rejects():
    """Corners must lie strictly inside (0, Nyquist)."""
    for fc in (0.0, -100.0, 8000.0, 9000.0):
        with pytest.raises(ValueError):
            one_pole_lp_coeff(fc, FS)


def test_tone_burst_geometry():
    """A 0.5 s on / 0.5 s off burst at -6 dBFS: 16000 samples, starts and ends
    the tone at exactly zero (half-Hann ramps), peaks at the calibration
    amplitude, and leaves the off segment silent."""
    tb = tone_burst(FS, 1000.0, -6.0, 0.5, 0.5)
    amp = amplitude_for_dbfs(-6.0)
    assert tb.size == 16000
    assert tb[0] == 0.0
    assert tb[7999] == 0.0
    assert float(np.max(np.abs(tb))) == pytest.approx(amp, abs=1e-9)
    assert np.all(tb[8000:] == 0.0)
    assert float(np.max(np.abs(tb[:80]))) < amp          # ramped in


def test_tone_burst_steady_level():
    """Over the steady mid-section the burst is a plain sine: rms x sqrt(2)
    equals the calibration amplitude (the IEC-style stimulus level)."""
    tb = tone_burst(FS, 1000.0, -6.0, 0.5, 0.5)
    mid = tb[2000:6000]
    assert float(np.sqrt(np.mean(mid ** 2)) * np.sqrt(2.0)) \
        == pytest.approx(amplitude_for_dbfs(-6.0), abs=1e-9)


def test_single_impulse_hand():
    """One sample of -6 dBFS at index 100 inside 0.35 s (5600 samples) of
    silence; levels outside [-20, 0] dBFS are refused."""
    x = single_impulse(FS, -6.0)
    assert x.size == 5600
    assert x[100] == pytest.approx(0.5011872, abs=1e-6)
    assert float(np.sum(np.abs(x))) == pytest.approx(0.5011872, abs=1e-6)
    for level in (-25.0, 5.0):
        with pytest.raises(ValueError):
            single_impulse(FS, level)


def test_wide_burst_peak_and_tail():
    """The door-slam burst peaks exactly at its calibration amplitude (it is
    normalised), spans 25 ms + a 0.35 s silent tail (6000 samples), and the
    tail is exactly zero."""
    wb = wide_burst(FS, -2.0, 25.0, np.random.default_rng(5))
    assert wb.size == 400 + 5600
    assert float(np.max(np.abs(wb))) == pytest.approx(10 ** (-0.1), abs=1e-9)
    assert np.all(wb[400:] == 0.0)


def test_speech_noise_rms_level():
    """The scene generator normalises to unit rms then applies the level:
    45 dB SPL -> rms 10^(-55/20) = 0.0017783, exactly, with or without the
    syllabic AM (the AM changes the shape, not the calibrated rms)."""
    for am in (True, False):
        y = speech_shaped_noise(1.0, FS, np.random.default_rng(7), 45.0,
                                syllabic_am=am)
        assert float(np.sqrt(np.mean(y * y))) \
            == pytest.approx(10 ** (-55.0 / 20.0), abs=1e-9)


def test_speech_noise_deterministic_per_seed():
    """Same seed, same samples bit-for-bit; a different seed re-rolls the
    noise (the scenes are seeded, the DSP is not random)."""
    a = speech_shaped_noise(0.5, FS, np.random.default_rng(11), 65.0)
    b = speech_shaped_noise(0.5, FS, np.random.default_rng(11), 65.0)
    c = speech_shaped_noise(0.5, FS, np.random.default_rng(12), 65.0)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_speech_noise_short_raises():
    """Scenes shorter than 16 samples are refused."""
    with pytest.raises(ValueError):
        speech_shaped_noise(0.0005, FS, np.random.default_rng(1), 45.0)


def test_make_programme_structure():
    """The programme is 8.375 s (134000 samples): whisper 0-3.5 s at rms
    10^-2.75, shout 3.5-7.0 s at 10^-0.25, quiet 7.0-8.0 s at 10^-3, then the
    98 dB SPL slam peaking at 10^-0.1 - each segment level verified against
    its hand value."""
    prog = make_programme(FS, np.random.default_rng(99))
    assert prog.size == 134000
    assert float(np.sqrt(np.mean(prog[:56000] ** 2))) \
        == pytest.approx(10 ** (-55.0 / 20.0), abs=1e-9)
    assert float(np.sqrt(np.mean(prog[56000:112000] ** 2))) \
        == pytest.approx(10 ** (-5.0 / 20.0), abs=1e-9)
    assert float(np.sqrt(np.mean(prog[112000:128000] ** 2))) \
        == pytest.approx(10 ** (-60.0 / 20.0), abs=1e-9)
    assert float(np.max(np.abs(prog[128000:]))) \
        == pytest.approx(10 ** (-2.0 / 20.0), abs=1e-9)
