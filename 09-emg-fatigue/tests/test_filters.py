"""Preprocessing chain and artefact mask: responses, mains removal, drift signature."""

import numpy as np
import pytest
from scipy import signal as sp_signal

from emg_fatigue import Faults, artefact_mask, design_hp, design_lp, filters

FS = 1000.0


def _interior(x, seconds=3.0):
    cut = int(seconds * FS)
    return x[cut:-cut]


@pytest.mark.parametrize("fn, fs", [(design_hp, 30.0), (design_lp, 800.0)])
def test_design_rejects_unusable_sample_rates(fn, fs):
    with pytest.raises(ValueError):
        fn(fs)


def test_highpass_rejects_movement_band_passes_emg():
    sos = design_hp(FS)
    at_5 = float(filters.response_db(sos, np.array([5.0]), FS)[0])
    at_10 = float(filters.response_db(sos, np.array([10.0]), FS)[0])
    at_100 = float(filters.response_db(sos, np.array([100.0]), FS)[0])
    assert at_5 <= -30.0
    assert at_10 <= -20.0
    assert at_100 >= -1.0


def test_lowpass_flat_in_band_steep_alias_rejection():
    sos = design_lp(FS)
    at_200 = float(filters.response_db(sos, np.array([200.0]), FS)[0])
    at_400 = float(filters.response_db(sos, np.array([400.0]), FS)[0])
    at_490 = float(filters.response_db(sos, np.array([490.0]), FS)[0])
    assert at_200 >= -1.0
    assert at_400 >= -1.0
    assert at_490 <= -20.0


def test_notch_is_surgical():
    sos = filters._notch_sos(50.0, FS)
    at_line = float(filters.response_db(sos, np.array([50.0]), FS)[0])
    at_neighbour = float(filters.response_db(sos, np.array([55.0]), FS)[0])
    at_below = float(filters.response_db(sos, np.array([45.0]), FS)[0])
    assert at_line <= -40.0
    assert at_neighbour >= -3.0
    assert at_below >= -3.0
    with pytest.raises(ValueError):
        filters._notch_sos(600.0, FS)     # above Nyquist


def test_chain_keeps_emg_tone_and_kills_mains_and_drift():
    t = np.arange(0.0, 20.0, 1.0 / FS)
    y_150 = filters.preprocess_channel_uv(np.sin(2 * np.pi * 150.0 * t), FS)
    y_50 = filters.preprocess_channel_uv(np.sin(2 * np.pi * 50.0 * t), FS)
    y_5 = filters.highpass_uv(np.sin(2 * np.pi * 5.0 * t), FS)
    y_100 = filters.highpass_uv(np.sin(2 * np.pi * 100.0 * t), FS)
    assert float(np.max(np.abs(_interior(y_150)))) >= 0.9      # EMG tone survives
    assert float(np.max(np.abs(_interior(y_50)))) <= 0.05      # mains gone
    assert float(np.max(np.abs(_interior(y_5)))) <= 0.05       # movement band gone
    assert float(np.max(np.abs(_interior(y_100)))) >= 0.9      # in-band tone survives


def test_artefact_mask_covers_tap_burst_and_dilates():
    t = np.arange(0.0, 20.0, 1.0 / FS)
    rng = np.random.default_rng(11)
    sos_bp = sp_signal.butter(4, [20.0, 400.0], btype="bandpass", fs=FS, output="sos")
    emg = 60.0 * sp_signal.sosfiltfilt(sos_bp, rng.normal(0.0, 1.0, t.size))
    burst = 2000.0 * np.exp(-0.5 * ((t - 10.0) / 0.08) ** 2) * np.sin(2 * np.pi * 90.0 * t)
    mask = artefact_mask(emg + burst, FS)
    core = mask[int(9.8 * FS):int(10.2 * FS)]
    assert float(np.mean(core)) >= 0.95
    assert mask[int(9.55 * FS):int(9.7 * FS)].any()            # dilated past the burst
    quiet = artefact_mask(emg, FS)
    assert float(np.mean(quiet)) <= 0.01


def test_artefact_mask_relative_rule_can_be_suppressed_for_qrs():
    """A regular 1 Hz spike train is ECG, not motion: with suppress_samples the relative
    rule stays quiet around the spikes (the absolute rule remains armed)."""
    t = np.arange(0.0, 20.0, 1.0 / FS)
    rng = np.random.default_rng(3)
    x = rng.normal(0.0, 20.0, t.size)                          # quiet-ish baseline
    spike_idx = (np.arange(1.0, 19.0) * FS).astype(int)
    for i in spike_idx:
        x[i - 4:i + 4] += 300.0                                # 300 uV spikes, sub-absolute
    mask_armed = artefact_mask(x, FS)
    mask_suppressed = artefact_mask(x, FS, suppress_samples=spike_idx)
    around = np.zeros(x.size, dtype=bool)
    for i in spike_idx:
        around[i - 80:i + 80] = True
    assert float(np.mean(mask_armed & around)) > 0.1           # spikes flagged as artefact
    assert float(np.mean(mask_suppressed & around)) < 0.02     # disarmed on the QRS train


def test_drift_pp_separates_detachment_from_tone():
    """A 3000 uV sub-Hz ramp passes the 2 Hz low-pass (drift pp ~ 3000); a 3000 uV pp
    90 Hz tone vanishes in it (< 1000 uV)."""
    t = np.arange(0.0, 36.0, 1.0 / FS)
    ramp = np.linspace(0.0, 3000.0, t.size)
    tone = 1500.0 * np.sin(2 * np.pi * 90.0 * t)
    assert filters.drift_pp_uv(ramp, FS) >= 2500.0
    assert filters.drift_pp_uv(tone, FS) <= 1000.0
    with pytest.raises(ValueError):
        filters.drift_pp_uv(np.ones(5), FS)


def test_rail_fraction():
    x = np.zeros(1000)
    x[:500] = 5000.0
    x[500:750] = -5000.0
    assert filters.rail_fraction(x, 5000.0) == pytest.approx(0.75)
    assert filters.rail_fraction(np.zeros(100), 5000.0) == 0.0
    with pytest.raises(ValueError):
        filters.rail_fraction(x, 0.0)


def test_notch_uv_rejects_bad_signal():
    with pytest.raises(ValueError):
        filters.notch_uv(np.ones(5), FS)
