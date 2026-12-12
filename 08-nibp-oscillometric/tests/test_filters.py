"""Signal chain: band-pass, median baseline, Hilbert envelope, smoothing, motion mask."""

import numpy as np
import pytest

from nibp_sim import filters

FS = 50.0


@pytest.mark.parametrize("fs_hz", [10.0])
def test_design_bandpass_rejects_unusable_rates(fs_hz):
    with pytest.raises(ValueError):
        filters.design_bandpass(fs_hz)


def test_bandpass_flat_in_band_rejects_respiration_and_alias():
    sos = filters.design_bandpass(FS)
    in_band = filters.bandpass_response_db(sos, np.array([0.7, 1.0, 1.5, 2.0, 3.0]), FS)
    assert float(np.max(np.abs(in_band))) <= 0.5
    resp = float(filters.bandpass_response_db(sos, [0.25], FS)[0])
    alias = float(filters.bandpass_response_db(sos, [20.0], FS)[0])
    assert resp <= -20.0
    assert alias <= -60.0


def test_baseline_median_tracks_a_ramp_exactly():
    """A median of a linear ramp is its centre value: the residual keeps only the oscillation."""
    t = np.arange(0.0, 40.0, 1.0 / FS)
    ramp = 165.0 - 3.0 * t
    baseline = filters.baseline_median_mmhg(ramp, FS)
    assert float(np.max(np.abs(baseline - ramp))) < 0.6 * 3.0 * (1.0 / FS) + 1e-9


def test_hilbert_envelope_of_a_known_am_tone():
    t = np.arange(0.0, 30.0, 1.0 / FS)
    am = 0.8 + 0.3 * np.sin(2 * np.pi * 0.1 * t)
    env = filters.smooth_envelope_mmhg(filters.hilbert_envelope_mmhg(am * np.sin(2 * np.pi * 1.2 * t)), FS)
    keep = slice(int(5 * FS), int(25 * FS))
    assert float(np.max(np.abs(env[keep] / am[keep] - 1))) < 0.03


@pytest.mark.parametrize("cutoff_hz", [FS / 2])
def test_smooth_envelope_rejects_cutoffs_at_or_above_nyquist(cutoff_hz):
    with pytest.raises(ValueError):
        filters.smooth_envelope_mmhg(np.ones(100), FS, cutoff_hz=cutoff_hz)


def test_motion_mask_quiet_on_a_clean_pulse():
    t = np.arange(0.0, 30.0, 1.0 / FS)
    ac = 1.2 * np.sin(2 * np.pi * 1.2 * t)          # a strong clean pulse, no artefact
    assert not filters.motion_mask(ac, FS).any()


def test_motion_mask_flags_bursts_and_isolated_spikes():
    t = np.arange(0.0, 30.0, 1.0 / FS)
    ac = 1.2 * np.sin(2 * np.pi * 1.2 * t)
    burst_window = (t >= 10.0) & (t <= 14.0)
    ac = ac + burst_window * 18.0 * np.sin(2 * np.pi * 1.7 * t)   # in-band burst, 15x the pulse
    mask = filters.motion_mask(ac, FS)
    assert mask[burst_window].mean() > 0.9
    quiet = ac * 0.0 + 0.15 * np.sin(2 * np.pi * 1.2 * t)
    quiet[int(20.0 * FS)] += 3.0                     # one 3 mmHg spike on a 0.15 mmHg baseline
    mask_spike = filters.motion_mask(quiet, FS)
    assert mask_spike[int(19.0 * FS):int(22.0 * FS)].any()   # spike flagged (and dilated)
    assert mask_spike[:int(15.0 * FS)].sum() < 0.05 * int(15.0 * FS)   # quiet stretch stays clean


def test_chain_sheds_a_ramp_and_keeps_a_stable_tone_envelope():
    """Equations (11)-(13): a bare deflation ramp produces no oscillation at all, and a tone
    riding the ramp gives a steady 1.2 Hz envelope (the absolute size of a synthetic tone is
    not an invariant - the 1 s median interacts with the tone period - so the chain is
    characterised by ramp rejection, frequency and stability, and calibrated in the pressure
    domain by the cohort fit)."""
    t = np.arange(0.0, 40.0, 1.0 / FS)
    ramp = 165.0 - 3.0 * t
    keep = (t > 5.0) & (t < 35.0)
    assert float(np.max(np.abs(filters.ac_signal_mmhg(ramp, FS)[keep]))) < 1e-9
    assert float(np.max(filters.oscillation_envelope_mmhg(ramp, FS)[keep])) < 1e-9

    tone = 1.0 * np.sin(2 * np.pi * 1.2 * t)
    env = filters.oscillation_envelope_mmhg(ramp + tone, FS)
    assert env[keep].std() / env[keep].mean() < 0.05
    assert 0.3 <= float(env[keep].mean()) <= 1.2
    spectrum = np.abs(np.fft.rfft(filters.ac_signal_mmhg(ramp + tone, FS)[keep]))
    freqs = np.fft.rfftfreq(int(keep.sum()), 1.0 / FS)
    assert freqs[int(np.argmax(spectrum))] == pytest.approx(1.2, abs=0.1)
    with pytest.raises(ValueError):
        filters.ac_signal_mmhg(np.ones(5), FS)
    with pytest.raises(ValueError):
        filters.baseline_median_mmhg(np.ones(5), FS)
