"""Physiology: firing law, fatigue dose, conduction velocity, force servo - hand-computed."""

import numpy as np
import pytest

from emg_fatigue import FATIGUE_BETA, LAMBDA_REF_40_PER_S, Subject, physiology


def tiny_subject(pct_mvc=50.0, lam=0.004, n=8):
    """Small fixed pool: sizes (0.5+k)/n, conduction 3-5.6 m/s, no background units."""
    size = (np.arange(n) + 0.5) / n
    return Subject(
        pct_mvc=pct_mvc, lambda_subj_per_s=lam, size=size,
        cv0_m_s=3.0 + 2.6 * size, twitch_f0=size ** 1.8,
        amp_uv=100.0 * (0.6 + size), depth_mm=np.full(n, 6.0),
        muap_sigma_mm=np.full(n, 8.0), triphasic=np.zeros(n, dtype=bool),
        is_background=np.zeros(n, dtype=bool),
    )


def test_sample_subject_pool_is_well_formed():
    subject = physiology.sample_subject(np.random.default_rng(8101), pct_mvc=60.0)
    assert subject.n_mu == 52                       # 40 active + 12 background
    assert np.all(np.diff(subject.size[:40]) > 0.0)  # active pool: Henneman order, ascending
    assert np.all((subject.size[40:] >= 0.05) & (subject.size[40:] <= 0.45))
    assert np.all(subject.cv0_m_s > 2.5) and np.all(subject.cv0_m_s < 6.5)
    assert np.all(subject.depth_mm >= 3.0) and np.all(subject.depth_mm <= 26.0)
    assert np.all(subject.amp_uv > 0.0)
    assert np.all(subject.is_background[40:])
    assert not np.any(subject.is_background[:40])
    assert 0.01 <= subject.tremor_sd <= 0.05        # TREMOR_SD 0.025 x U(0.7, 1.3)


def test_sample_subject_preserves_explicit_parameters():
    subject = physiology.sample_subject(np.random.default_rng(2), pct_mvc=55.0,
                                        lambda_subj_per_s=0.0055)
    assert subject.pct_mvc == 55.0
    assert subject.lambda_subj_per_s == 0.0055


def test_sample_subject_dose_law_within_subject_spread():
    """lambda = lambda_40 * (pct/40)^1.5 with log-normal spread sigma = 0.12:
    at 80 %MVC the mean is 0.0031 * 2^(1.5) = 0.008768 /s."""
    lam = [physiology.sample_subject(np.random.default_rng(s), pct_mvc=80.0).lambda_subj_per_s
           for s in range(30)]
    mean_expected = LAMBDA_REF_40_PER_S * (2.0 ** FATIGUE_BETA)
    assert abs(np.mean(lam) - mean_expected) <= 0.15 * mean_expected


def test_firing_law_hand_computed():
    """Equation (4): r = clip(8 + 24 (D - theta)/(1 - theta), 8, 32) * (1 - 0.25 fatigue).
    Drive 0.5: theta 0.25 -> 16 Hz; theta 0.75 -> not recruited (0 Hz). With fatigue 0.5:
    16 * 0.875 = 14 Hz."""
    subject = tiny_subject(n=2)                     # sizes 0.25, 0.75
    rates = physiology.firing_rates_hz(0.5, subject, np.zeros(2))
    assert rates[0] == pytest.approx(16.0, abs=1e-12)
    assert rates[1] == 0.0
    rates_fat = physiology.firing_rates_hz(0.5, subject, np.full(2, 0.5))
    assert rates_fat[0] == pytest.approx(14.0, abs=1e-12)
    rates_sat = physiology.firing_rates_hz(1.05, subject, np.zeros(2))
    assert rates_sat[0] == pytest.approx(32.0, abs=1e-12)   # R_MAX clip
    # drive 0.3 just above theta 0.25: r = 8 + 24*(0.05/0.75) = 9.6 Hz
    assert physiology.firing_rates_hz(0.3, subject, np.zeros(2))[0] == pytest.approx(9.6, abs=1e-12)
    assert physiology.firing_rates_hz(0.3, subject, np.zeros(2))[1] == 0.0   # theta 0.75 silent


def test_fatigue_at_linear_dose_with_cap():
    """Equation (5): fatigue = lambda*t*(1 + 0.6 (s - 0.5)), capped at 0.5.
    lambda 0.004, unit 6 of 8 (s = 0.8125): boost = 1.1875; at t = 100 s: 0.475 (no cap);
    at t = 110 s: 0.5225 -> capped to 0.5."""
    subject = tiny_subject(lam=0.004, n=8)
    fat = physiology.fatigue_at(np.array([0.0, 100.0, 110.0]), subject)
    assert np.all(fat[0] == 0.0)
    assert fat[1, 6] == pytest.approx(0.004 * 100.0 * 1.1875, abs=1e-12)
    assert fat[2, 6] == 0.5                         # FATIGUE_CAP
    assert np.all(fat <= 0.5)


def test_conduction_velocity_model():
    subject = tiny_subject()
    fat = np.full(subject.n_mu, 0.3)
    v = physiology.conduction_velocity_m_s(subject, fat)
    assert np.allclose(v, subject.cv0_m_s * 0.7, atol=1e-12)


def test_twitch_forces_decline():
    subject = tiny_subject()
    fat = np.full(subject.n_mu, 0.4)
    f = physiology.twitch_forces(subject, fat)
    assert np.allclose(f, subject.twitch_f0 * (1.0 - 0.45 * 0.4), atol=1e-12)


def test_force_and_mvc_reference():
    """F(D_MAX, fresh) is the 100 %MVC reference; F(0, ...) = 0 (nothing recruited)."""
    subject = tiny_subject()
    f_mvc = physiology.mvc_force_norm(subject)
    assert f_mvc > 0.0
    assert physiology.total_force_norm(subject, 0.0, np.zeros(subject.n_mu)) == 0.0
    assert physiology.total_force_norm(subject, physiology.D_MAX, np.zeros(subject.n_mu)) \
        == pytest.approx(f_mvc, rel=1e-12)


def test_solve_drive_recovers_targets():
    subject = tiny_subject()
    for target in (0.2, 0.5, 0.8):
        drive = physiology.solve_drive(subject, target, np.zeros(subject.n_mu))
        achieved = physiology.total_force_norm(subject, drive, np.zeros(subject.n_mu)) \
            / physiology.mvc_force_norm(subject)
        assert achieved == pytest.approx(target, abs=1e-3)
    with pytest.raises(ValueError):
        physiology.solve_drive(subject, 0.0, np.zeros(subject.n_mu))
    with pytest.raises(ValueError):
        physiology.solve_drive(subject, 1.5, np.zeros(subject.n_mu))


@pytest.mark.parametrize("mutation", [
    lambda s: replace_pct(s, 2.0),
    lambda s: replace_pct(s, 99.0),
    lambda s: Subject(**{**s.__dict__, "lambda_subj_per_s": -0.001}),
    lambda s: Subject(**{**s.__dict__, "cv0_m_s": s.cv0_m_s * 10.0}),
    lambda s: Subject(**{**s.__dict__, "depth_mm": s.depth_mm - 10.0}),
    lambda s: Subject(**{**s.__dict__, "muap_sigma_mm": s.muap_sigma_mm * 0.01}),
    lambda s: Subject(**{**s.__dict__, "tremor_sd": 0.5}),
])
def test_validate_subject_rejects_impossible_parameters(mutation):
    subject = tiny_subject()
    with pytest.raises(ValueError):
        physiology.validate_subject(mutation(subject))


def replace_pct(subject, pct):
    return Subject(**{**subject.__dict__, "pct_mvc": pct})


def test_run_servo_holds_target_and_exhausts():
    subject = tiny_subject(pct_mvc=50.0, lam=0.006)
    servo = physiology.run_servo(subject, 12.0, np.random.default_rng(8105))
    assert np.all(servo.drive >= 0.0) and np.all(servo.drive <= physiology.D_MAX + 1e-12)
    mid = (servo.time_s >= 4.0) & (servo.time_s <= 10.0)
    assert float(np.mean(servo.force_frac[mid])) == pytest.approx(0.5, abs=0.03)
    exhausted = physiology.run_servo(subject, 12.0, np.random.default_rng(8106),
                                     exhaustion_s=6.0)
    late = exhausted.time_s >= 10.0
    assert float(np.max(exhausted.force_frac[late])) < 0.85 * 0.5


def test_mean_rate_per_mu_is_positive_for_recruited_units():
    subject = tiny_subject(pct_mvc=60.0)
    servo = physiology.run_servo(subject, 8.0, np.random.default_rng(8107))
    rates = servo.mean_rate_per_mu(subject)
    big = rates[subject.size >= 0.8]
    assert np.all(big > 0.0)
    assert np.all(big <= 32.0 + 1e-9)
