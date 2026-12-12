"""Synthesis: configs, geometry, waveforms, kernels and the contraction integrator."""

import numpy as np
import pytest

from emg_fatigue import Faults, SimConfig, synth


def tiny_subject(lam=0.004, n=8):
    from emg_fatigue import Subject
    size = (np.arange(n) + 0.5) / n
    return Subject(
        pct_mvc=50.0, lambda_subj_per_s=lam, size=size,
        cv0_m_s=3.0 + 2.6 * size, twitch_f0=size ** 1.8,
        amp_uv=100.0 * (0.6 + size), depth_mm=np.full(n, 6.0),
        muap_sigma_mm=np.full(n, 8.0), triphasic=np.zeros(n, dtype=bool),
        is_background=np.zeros(n, dtype=bool),
    )


@pytest.mark.parametrize("kwargs", [
    dict(fs_hz=100.0), dict(duration_s=1000.0), dict(n_channels=1), dict(ied_mm=0.0),
    dict(noise_sd_uv=0.0), dict(segment_s=20.0), dict(full_scale_uv=0.0),
])
def test_sim_config_validation(kwargs):
    with pytest.raises(ValueError):
        SimConfig(**kwargs)


def test_channel_offsets_hand_computed():
    assert np.allclose(SimConfig(n_channels=6, ied_mm=10.0).channel_offsets_mm,
                       [-25.0, -15.0, -5.0, 5.0, 15.0, 25.0])
    assert np.allclose(SimConfig(n_channels=5, ied_mm=10.0).channel_offsets_mm,
                       [-20.0, -10.0, 0.0, 10.0, 20.0])   # odd count sits on the IZ


@pytest.mark.parametrize("kwargs", [
    dict(line_freq_hz=55.0, line_amp_uv=100.0),
    dict(line_amp_uv=100.0),
    dict(motion_taps_s=(5.0,), motion_amp_uv=0.0),
    dict(ecg_bpm=400.0),
    dict(noise_scale=0.0),
    dict(detach_channels=(1,), dropout_channels=(1,)),
    dict(exhaustion_s=0.0),
])
def test_faults_validation(kwargs):
    with pytest.raises(ValueError):
        Faults(**kwargs)


def test_tissue_lambda_hand_computed():
    assert float(synth.tissue_lambda_mm(10.0)) == pytest.approx(1.8 + 1.4, abs=1e-12)
    assert np.allclose(synth.tissue_lambda_mm(np.array([0.0, 20.0])), [1.8, 4.6])


def test_muap_profiles_normalized_and_biphasic_or_triphasic():
    subject = tiny_subject()
    z_mm = synth.spatial_grid_mm(SimConfig(), subject)
    profiles = synth.muap_spatial_profiles(subject, z_mm)
    assert profiles.shape == (subject.n_mu, z_mm.size)
    assert np.allclose(np.max(np.abs(profiles), axis=1), 1.0, atol=1e-9)
    center = int(np.argmin(np.abs(z_mm)))
    assert profiles[0, center] > 0.9              # biphasic peaks at the IZ
    assert np.min(profiles[0]) < -0.2             # biphasic has a negative lobe
    subject_t = synth.Subject.__new__(synth.Subject) if False else None
    # a triphasic unit flips sign at the IZ
    subject_tr = tiny_subject(n=3)
    object.__setattr__(subject_tr, "triphasic", np.array([False, False, True]))
    prof_tr = synth.muap_spatial_profiles(subject_tr, z_mm)
    assert abs(prof_tr[2, center]) < 0.2          # triphasic crosses zero at the IZ


def test_band_kernel_stats_of_a_known_tone():
    fs = 1000.0
    tau = np.arange(64) / fs
    kernel = 10.0 * np.sin(2 * np.pi * 100.0 * tau) * np.exp(-tau * 20.0)
    mnf, power = synth.band_kernel_stats(kernel, fs, (20.0, 400.0))
    assert mnf == pytest.approx(100.0, abs=3.0)
    assert power > 0.0
    with pytest.raises(ValueError):
        synth.band_kernel_stats(np.zeros(64), fs, (20.0, 400.0))  # no power at all
    with pytest.raises(ValueError):
        synth.band_kernel_stats(np.ones(4), fs, (20.0, 400.0))    # fewer than 8 samples


def test_kernel_spectral_and_temporal_scaling_with_conduction_velocity():
    """Equation (14): every temporal feature of the kernel scales with 1/v, so its in-band
    MNF scales with v. At 0.9 v0 the MNF ratio is 0.9 and the peak arrives 1/0.9 later."""
    subject = tiny_subject(n=12)
    cfg = SimConfig()
    z_mm = synth.spatial_grid_mm(cfg, subject)
    profiles = synth.muap_spatial_profiles(subject, z_mm)
    k_fast = synth.channel_kernels(subject, profiles, z_mm, subject.cv0_m_s, cfg, 240)
    k_slow = synth.channel_kernels(subject, profiles, z_mm, 0.9 * subject.cv0_m_s, cfg, 240)
    k = int(np.argmax(subject.amp_uv))
    mnf_fast, _ = synth.band_kernel_stats(k_fast[k, 0], cfg.fs_hz, (20.0, 400.0))
    mnf_slow, _ = synth.band_kernel_stats(k_slow[k, 0], cfg.fs_hz, (20.0, 400.0))
    assert mnf_slow / mnf_fast == pytest.approx(0.9, abs=0.03)
    far = int(np.argmax(np.abs(cfg.channel_offsets_mm)))
    tp_fast = float(np.argmax(np.abs(k_fast[k, far])))
    tp_slow = float(np.argmax(np.abs(k_slow[k, far])))
    assert abs(tp_slow - tp_fast / 0.9) <= 2.0


def test_line_waveform_frequency_and_amplitude():
    t = np.arange(0.0, 10.0, 0.001)
    rng = np.random.default_rng(5)
    none = synth.line_waveform_uv(t, Faults(), rng)
    assert np.all(none == 0.0)
    wave = synth.line_waveform_uv(t, Faults(line_freq_hz=50.0, line_amp_uv=300.0), rng)
    spectrum = np.abs(np.fft.rfft(wave))
    freqs = np.fft.rfftfreq(t.size, 0.001)
    assert freqs[int(np.argmax(spectrum))] == pytest.approx(50.0, abs=0.2)
    assert np.max(np.abs(wave)) == pytest.approx(300.0 * 1.3, rel=0.3)  # fundamental + 0.3x harmonic


def test_ecg_waveform_train_shape():
    t = np.arange(0.0, 30.0, 0.001)
    none = synth.ecg_waveform_uv(t, Faults(), np.random.default_rng(6))
    assert np.all(none == 0.0)
    wave = synth.ecg_waveform_uv(t, Faults(ecg_amp_uv=1000.0, ecg_bpm=60.0),
                                 np.random.default_rng(6))
    assert np.max(np.abs(wave)) == pytest.approx(1000.0, rel=1e-6)      # normalized to amp
    qrs = wave > 0.5 * 1000.0                  # the positive QRS lobe only (one per beat)
    groups = int(np.sum(np.diff(qrs.astype(int)) == 1))
    assert 27 <= groups <= 33                                          # ~30 beats at 60 bpm


def test_run_contraction_deterministic_and_well_formed():
    from emg_fatigue import analyze
    subject = tiny_subject(n=10)
    cfg = SimConfig(duration_s=4.0)
    result_a = synth.run_contraction(subject, seed=8105, config=cfg)
    result_b = synth.run_contraction(subject, seed=8105, config=cfg)
    result_c = synth.run_contraction(subject, seed=8106, config=cfg)
    assert np.array_equal(result_a.recording.data_uv, result_b.recording.data_uv)
    assert not np.array_equal(result_a.recording.data_uv, result_c.recording.data_uv)
    rec = result_a.recording
    assert rec.data_uv.shape == (6, 4000)
    assert rec.fs_hz == 1000.0
    assert np.all(rec.force_frac >= 0.0)
    assert rec.target_frac == pytest.approx(0.5)
    planted = result_a.planted
    assert 20.0 <= planted.mnf0_pool_hz <= 400.0
    assert planted.cv_end_pool_m_s < planted.cv0_pool_m_s
    assert planted.fatigue_index_per_s > 0.0
    lam = subject.lambda_per_mu
    assert np.min(lam) <= planted.fatigue_index_per_s <= np.max(lam)


def test_detach_and_dropout_replace_the_channel():
    subject = tiny_subject(n=10)
    cfg = SimConfig(duration_s=4.0)
    from emg_fatigue import filters
    detach = synth.run_contraction(subject, seed=8105, config=cfg,
                                   faults=Faults(detach_channels=(2,)))
    drift = [filters.drift_pp_uv(detach.recording.data_uv[ch], 1000.0) for ch in range(6)]
    assert drift[2] > 2500.0
    assert max(v for i, v in enumerate(drift) if i != 2) < 500.0
    drop = synth.run_contraction(subject, seed=8105, config=cfg,
                                 faults=Faults(dropout_channels=(2,)))
    rms = [float(np.sqrt(np.mean(drop.recording.data_uv[ch] ** 2))) for ch in range(6)]
    assert rms[2] < 4.0
    assert min(v for i, v in enumerate(rms) if i != 2) > 10.0
