"""STFT and spectral moments: hand-computed MNF/MDF, grid geometry, mains ratio."""

import numpy as np
import pytest

from emg_fatigue import SpectralConfig, spectral_moments, stft_psd, window_mnf_mdf, window_rms_uv
from emg_fatigue import spectral

FS = 1000.0


def test_spectral_moments_hand_computed_step_bins():
    """freqs [50, 100, 200], power [1, 3, 0] in a (20, 400) band:
    MNF = (50*1 + 100*3 + 200*0)/4 = 87.5 Hz; the cumulative curve 0.25 -> 1.0 crosses 0.5
    a third of the way from 50 to 100 Hz, so the interpolated MDF is 66.667 Hz."""
    mnf, mdf = spectral_moments(np.array([1.0, 3.0, 0.0]), np.array([50.0, 100.0, 200.0]),
                                (20.0, 400.0))
    assert mnf == pytest.approx(87.5, abs=1e-12)
    assert mdf == pytest.approx(50.0 + 50.0 / 3.0, abs=1e-12)


def test_spectral_mdf_interpolates_between_bins():
    """freqs [0, 100, 200], power [1, 2, 1]: cumulative 0.25, 0.75, 1.0 crosses 0.5 halfway
    between the first two bins -> MDF = 50 Hz; MNF = (0 + 200 + 200)/4 = 100 Hz."""
    mnf, mdf = spectral_moments(np.array([1.0, 2.0, 1.0]), np.array([0.0, 100.0, 200.0]),
                                (0.0, 400.0))
    assert mnf == pytest.approx(100.0, abs=1e-12)
    assert mdf == pytest.approx(50.0, abs=1e-12)


def test_spectral_moments_ignore_out_of_band_power():
    """A huge DC spike must not move the in-band moments (band restriction is the point).
    In-band power [1, 2, 1] at [80, 160, 240] Hz: MNF = 160 Hz, cumulative 0.25 -> 0.75
    crosses 0.5 halfway from 80 to 160 Hz -> MDF = 120 Hz."""
    freqs = np.array([0.0, 80.0, 160.0, 240.0])
    psd = np.array([1.0e9, 1.0, 2.0, 1.0])
    mnf, mdf = spectral_moments(psd, freqs, (20.0, 400.0))
    assert mnf == pytest.approx((80.0 + 2.0 * 160.0 + 240.0) / 4.0, abs=1e-9)
    assert mdf == pytest.approx(120.0, abs=1e-9)


@pytest.mark.parametrize("psd, freqs, band", [
    (np.zeros(5), np.arange(5) * 50.0, (20.0, 400.0)),       # no power in the band
    (np.ones(5), np.array([450.0, 460.0, 470.0, 480.0, 490.0]), (20.0, 400.0)),  # empty band
    (np.ones(5), np.arange(4.0), (20.0, 400.0)),             # shape mismatch
    (np.array([1.0]), np.array([100.0]), (20.0, 400.0)),     # too few bins
])
def test_spectral_moments_reject_degenerate_input(psd, freqs, band):
    with pytest.raises(ValueError):
        spectral_moments(psd, freqs, band)


def test_window_mnf_mdf_of_a_pure_tone():
    """An 80 Hz sine has MNF = MDF = 80 Hz in every window (Hann leakage stays inside 1 Hz)."""
    t = np.arange(0.0, 3.0, 1.0 / FS)
    times, mnf, mdf = window_mnf_mdf(np.sin(2 * np.pi * 80.0 * t), FS, SpectralConfig())
    assert np.all(np.abs(mnf - 80.0) <= 1.0)
    assert np.all(np.abs(mdf - 80.0) <= 1.5)
    assert times.size == mnf.size == mdf.size


def test_stft_grid_geometry_hand_computed():
    """3 s at 1 kHz, window 0.512 s, hop 0.256 s: nper 512, 10 windows, centres at
    (m*256 + 256)/1000 s -> 0.256 ... 2.560 s."""
    t = np.arange(0.0, 3.0, 1.0 / FS)
    times, freqs, psd = stft_psd(t, FS, SpectralConfig())
    assert times.size == 10
    assert times[0] == pytest.approx(0.256, abs=1e-9)
    assert times[-1] == pytest.approx(2.560, abs=1e-9)
    assert psd.shape == (1025, 10)          # rfft of nfft 2048
    assert freqs[-1] == pytest.approx(500.0, abs=1e-9)


def test_window_count_partial_window_dropped():
    """1 s of samples with a 0.512 s window and 0.256 s hop: 1 + (1000-512)//256 = 2 windows."""
    t = np.arange(0.0, 1.0, 1.0 / FS)
    times, _mnf, _mdf = window_mnf_mdf(np.sin(2 * np.pi * 100.0 * t), FS, SpectralConfig())
    assert times.size == 2
    assert times[1] == pytest.approx(0.512, abs=1e-9)


@pytest.mark.parametrize("kwargs", [
    dict(window_s=10.0),                    # window outside 0.02-4 s
    dict(hop_s=0.6, window_s=0.5),          # hop above the window
    dict(nfft=100),                         # not a power of two
    dict(nfft=32),                          # below the 64 floor
    dict(band_hz=(400.0, 20.0)),            # inverted band
    dict(band_hz=(0.0, 200.0)),             # lower edge must be positive
])
def test_spectral_config_validation(kwargs):
    with pytest.raises(ValueError):
        SpectralConfig(**kwargs)


def test_stft_rejects_signal_shorter_than_one_window():
    with pytest.raises(ValueError):
        stft_psd(np.ones(100), FS, SpectralConfig())


def test_window_rms_hand_computed():
    t = np.arange(0.0, 3.0, 1.0 / FS)
    times, rms_const = window_rms_uv(np.full(t.size, 3.0), FS, SpectralConfig())
    assert np.all(rms_const == pytest.approx(3.0, abs=1e-12))
    _times, rms_sine = window_rms_uv(2.0 * np.sin(2 * np.pi * 100.0 * t), FS, SpectralConfig())
    assert np.all(np.abs(rms_sine - np.sqrt(2.0)) <= 0.02 * np.sqrt(2.0))
    with pytest.raises(ValueError):
        window_rms_uv(np.ones(100), FS, SpectralConfig())


def test_band_power_ratio_hand_computed():
    """Flat PSD of 1 with a 1000-tall line over bins 49-51 Hz, guard 1.5 Hz, background
    (30, 45) and (66, 90): line mean = 1000, background median = 1 -> ratio 1000."""
    freqs = np.arange(0.0, 500.0, 1.0)
    psd = np.ones_like(freqs)
    psd[49:52] = 1000.0
    ratio = spectral.band_power_ratio(psd, freqs, 50.0, 1.5, [(30.0, 45.0), (66.0, 90.0)])
    assert ratio == pytest.approx(1000.0, abs=1e-6)
    clean = spectral.band_power_ratio(np.ones_like(freqs), freqs, 50.0, 1.5,
                                      [(30.0, 45.0), (66.0, 90.0)])
    assert clean == pytest.approx(1.0, abs=1e-9)
    with pytest.raises(ValueError):
        spectral.band_power_ratio(psd, freqs, 50.0, 1.5, [])  # no background bands
