"""Synthetic physiology: pulse shape, arterial compliance, beat schedule, waveform."""

import numpy as np
import pytest

from nibp_sim.physiology import (BeatSchedule, Subject, arterial_pressure_mv, arterial_volume_norm,
                                 beat_volume_norm, build_beat_schedule, pulse_shape, sample_subject,
                                 validate_subject)


def test_pulse_shape_rises_to_one_and_ends_near_zero():
    u = np.linspace(0.0, 1.0, 101)
    s = pulse_shape(u)
    assert s[0] == pytest.approx(0.0, abs=1e-9)
    assert s[int(0.12 * 100)] == pytest.approx(1.0, abs=0.01)   # peak at the end of the upstroke
    assert abs(s[-1]) < 0.02                                    # renormalised to end at 0
    assert np.all(np.diff(s[:13]) > 0.0)                        # monotone upstroke


def test_arterial_volume_bounded_and_collapse_side_steeper():
    subject = Subject(sbp_mmhg=120.0, dbp_mmhg=80.0, hr_bpm=72.0)
    p_tm = np.arange(-60.0, 120.0, 0.5)
    volume = arterial_volume_norm(p_tm, subject)
    assert np.all((volume >= 0.0) & (volume <= 1.0))
    slope_below = (arterial_volume_norm(-1.0, subject) - arterial_volume_norm(-2.0, subject))
    slope_above = (arterial_volume_norm(2.0, subject) - arterial_volume_norm(1.0, subject))
    assert slope_below > 1.8 * slope_above          # k_collapse 0.18 vs k_open 0.065
    assert arterial_volume_norm(400.0, subject) > arterial_volume_norm(100.0, subject)
    # recruitment keeps the vessels from fully saturating: V keeps rising slowly


def test_beat_volume_peaks_near_map():
    """Equation (7) is bell shaped with its peak within a quarter pulse pressure of MAP."""
    subject = Subject(sbp_mmhg=132.0, dbp_mmhg=88.0, hr_bpm=72.0, tissue_offset_mmhg=0.0)
    grid = np.arange(30.0, 200.0, 0.25)
    swing = np.array([beat_volume_norm(p, 132.0, 88.0, subject) for p in grid])
    peak_p = float(grid[int(np.argmax(swing))])
    map_true = 88.0 + (132.0 - 88.0) / 3.0
    assert abs(peak_p - map_true) <= 0.25 * subject.pulse_pressure_mmhg
    assert swing[0] < 0.25 * swing.max()            # far below DBP: swing much smaller
    assert swing[-1] < 0.2 * swing.max()            # vessels open: swing decays


def test_subject_map_and_pulse_pressure_properties():
    subject = Subject(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0)
    assert subject.map_mmhg == pytest.approx(82.0 + (124.0 - 82.0) / 3.0)
    assert subject.pulse_pressure_mmhg == 42.0
    schedule = BeatSchedule(np.array([0.0, 1.0, 2.0]), np.array([1.0, 1.0, 1.0]),
                            np.array([1.0, 1.0, 1.0]), np.array([1.0, 1.0, 1.0]),
                            np.array([1.0, 1.0, 1.0]))
    assert schedule.index_at(-0.5) == -1
    assert schedule.index_at(0.5) == 0
    assert schedule.index_at(1.5) == 1
    assert schedule.phase_at(1.25) == (1, pytest.approx(0.25, abs=1e-6))
    assert schedule.phase_at(-1.0) == (-1, 0.0)


@pytest.mark.parametrize("kwargs", [
    dict(sbp_mmhg=-5.0, dbp_mmhg=40.0),
    dict(sbp_mmhg=100.0, dbp_mmhg=120.0),
    dict(hr_bpm=0.0),
    dict(recruit_weight=1.5),
])
def test_subject_validation_rejects_impossible_values(kwargs):
    base = dict(sbp_mmhg=120.0, dbp_mmhg=80.0, hr_bpm=72.0)
    base.update(kwargs)
    with pytest.raises(ValueError):
        Subject(**base)


def test_sample_subject_draws_a_valid_population():
    rng = np.random.default_rng(9)
    subjects = [sample_subject(rng) for _ in range(30)]
    for subject in subjects:
        validate_subject(subject)                    # must not raise
        assert 95.0 <= subject.sbp_mmhg <= 175.0
        assert 28.0 <= subject.pulse_pressure_mmhg <= 75.0
        assert subject.map_mmhg == pytest.approx(subject.dbp_mmhg
                                                 + subject.pulse_pressure_mmhg / 3.0)
    rates = [s.hr_bpm for s in subjects]
    assert min(rates) < 80.0 < max(rates)


def test_beat_schedule_tracks_heart_rate_and_respiration():
    subject = Subject(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0, resp_sbp_amp_mmhg=2.5)
    schedule = build_beat_schedule(subject, 120.0, np.random.default_rng(10))
    assert np.all(np.diff(schedule.beat_start_s) > 0.0)
    mean_rr = float(np.mean(schedule.rr_s[20:80]))
    assert mean_rr == pytest.approx(60.0 / 72.0, rel=0.03)
    assert schedule.sbp_mmhg.max() > subject.sbp_mmhg            # respiration rides on top
    assert schedule.sbp_mmhg.min() < subject.sbp_mmhg


def test_beat_schedule_ectopy_pattern():
    subject = Subject(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0, arrhythmia=True)
    schedule = build_beat_schedule(subject, 60.0, np.random.default_rng(11))
    rr = schedule.rr_s
    assert np.all(rr[2::3] < rr[3::3])              # every third beat premature, next is the pause
    assert np.all(schedule.volume_ml[2::3] < 0.6)   # ectopics pulse with less volume


def test_arterial_waveform_extremes_match_beat_pressures():
    subject = Subject(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0)
    schedule = build_beat_schedule(subject, 45.0, np.random.default_rng(12))
    t = np.arange(0.0, 45.0, 0.0005)
    wave = arterial_pressure_mv(t, schedule, subject)
    worst = 0.0
    for k in range(20, 40):
        in_beat = (t >= schedule.beat_start_s[k]) & (t < schedule.beat_start_s[k] + schedule.rr_s[k])
        worst = max(worst, abs(float(np.max(wave[in_beat])) - schedule.sbp_mmhg[k]),
                    abs(float(np.min(wave[in_beat])) - schedule.dbp_mmhg[k]))
    assert worst < 0.3


