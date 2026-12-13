"""The engine: config validation, streaming session behaviour, status flags,
withhold contract, steady-state mask and the Youden-threshold calibration."""

from dataclasses import dataclass, replace

import numpy as np
import pytest

from eeg_alpha import (WITHHOLD_MASK, AlphaEngine, EngineConfig, Faults, State,
                       Status, ThresholdCalibration, analyze_session,
                       generate_session, sample_subject, steady_state_mask)

R, O = int(State.RELAX), int(State.EYES_OPEN)


@dataclass(frozen=True)
class _StubResult:
    """Only the attributes ThresholdCalibration.fit / steady_state_mask read."""
    alpha_env_uv: np.ndarray
    scored: np.ndarray
    true_state_hops: np.ndarray
    hop_times_s: np.ndarray


def test_engine_config_defaults_and_derived():
    cfg = EngineConfig()
    assert cfg.threshold_off_factor == pytest.approx(0.82)
    assert cfg.block_samples == 31                       # 0.125 s x 250 Hz, rounded
    assert cfg.rms_window_s == 0.5
    assert cfg == EngineConfig()                         # main.py uses the defaults


def test_engine_config_rejects_invalid():
    invalid = [
        dict(fs_hz=100.0),                               # below 125 Hz
        dict(block_s=2.0),                               # above 1 s
        dict(rms_window_s=0.05),                         # below block_s
        dict(rms_window_s=6.0),                          # above 5 s
        dict(settle_s=0.3),                              # must cover the window
        dict(hysteresis_frac=1.0),
        dict(engage_dwell_s=-1.0),
        dict(min_scoring_channels=0),
        dict(min_scoring_channels=9),
        dict(min_session_s=0.0),
        dict(blink_detect_uv=0.0),
        dict(blink_max_frac=0.0),
        dict(rail_frac_max=1.0),
        dict(drowsy_ratio=0.5, drowsy_release_ratio=0.6),
        dict(drowsy_dwell_s=-1.0),
        dict(mains_check_interval_s=0.0),
        dict(drift_window_s=0.0),
        dict(pop_hold_s=-1.0),
    ]
    rejected = 0
    for kwargs in invalid:
        try:
            EngineConfig(**kwargs)
        except ValueError:
            rejected += 1
    assert rejected == len(invalid)
    with pytest.raises(ValueError):
        AlphaEngine(EngineConfig(), 0.0)                 # threshold must be > 0


def test_withhold_mask_contract():
    """Gates that unscore a hop; flags that only inform must NOT withhold."""
    for flag in (Status.BLINK, Status.SATURATED, Status.ELECTRODE_POP,
                 Status.IMPEDANCE_DRIFT, Status.AMPLITUDE_RANGE,
                 Status.LOW_CHANNELS, Status.TOO_SHORT):
        assert bool(flag & WITHHOLD_MASK)
    for flag in (Status.POWERLINE, Status.DROWSY, Status.CHANNEL_OFF, Status.OK):
        assert not (flag & WITHHOLD_MASK)


def test_steady_state_mask_hand():
    """Guard 1.0 s = 8 hops after the transition at hop 5; guard 0.25 s = 2 hops.
    The session start is kept (settle already unscores it)."""
    state = np.array([O] * 5 + [R] * 5)
    times = np.arange(10) * 0.125
    stub = _StubResult(np.zeros(10), np.ones(10, bool), state, times)
    assert steady_state_mask(stub, 1.0).tolist() == [True] * 5 + [False] * 5
    assert steady_state_mask(stub, 0.25).tolist() == [True] * 5 + [False] * 2 \
        + [True] * 3


def test_threshold_calibration_hand_computed_case():
    """120 relax hops (10x4.0, 100x5.0, 10x6.0 uV) then 120 eyes-open hops
    (80x1.0, 10x2.0, 10x3.0), all scored, 2.5 s guard around the transition.
    Hand: floor = open p99.9 + 0.3 = 3.3; every cut in [3.3, 5.0) gives
    TPR = 110/120, FPR = 0, J = 110/120, and ties resolve to the HIGHEST
    candidate -> the winner lands in [4.0, 5.0) (a cut at 5.0 would drop the
    5.0 uV hops from the TPR). d' = (5.0 - 1.3) / sqrt((1/6 + 0.41)/2)."""
    env = np.zeros(240)
    env[0:10] = 4.0
    env[10:110] = 5.0
    env[110:120] = 6.0
    env[140:220] = 1.0
    env[220:230] = 2.0
    env[230:240] = 3.0
    state = np.array([R] * 120 + [O] * 120)
    stub = _StubResult(env, np.ones(240, dtype=bool), state,
                       np.arange(240) * 0.125)
    cal = ThresholdCalibration.fit([(None, stub)])
    assert 4.0 <= cal.threshold_uv < 5.0
    assert cal.tpr == pytest.approx(110.0 / 120.0, abs=1e-12)
    assert cal.fpr == 0.0
    assert cal.youden_j == pytest.approx(110.0 / 120.0, abs=1e-12)
    expected_d = 3.7 / np.sqrt((1.0 / 6.0 + 0.41) / 2.0)
    assert cal.d_prime == pytest.approx(expected_d, abs=1e-3)
    assert cal.relax_median_uv == pytest.approx(5.0, abs=1e-12)
    assert cal.open_median_uv == pytest.approx(1.0, abs=1e-12)
    assert (cal.n_relax_hops, cal.n_open_hops, cal.n_sessions) == (120, 100, 1)


def test_threshold_calibration_needs_enough_hops():
    env = np.concatenate([np.full(30, 6.0), np.full(30, 1.0)])
    state = np.array([R] * 30 + [O] * 30)
    stub = _StubResult(env, np.ones(60, dtype=bool), state, np.arange(60) * 0.125)
    with pytest.raises(ValueError):
        ThresholdCalibration.fit([(None, stub)])


def _clean_subject(seed):
    return replace(sample_subject(np.random.default_rng(seed)),
                   blink_rate_per_min=0.0, slow_eye_amp_uv=0.0)


def test_analyze_session_hop_grid_and_settle():
    """30 s at 250 Hz, 31-sample blocks -> ceil(7500/31) = 242 hops; nothing is
    scored before the 2 s settle; the thresholds pass through as given."""
    rec = generate_session(_clean_subject(42), 30.0, 43)
    res = analyze_session(rec, EngineConfig(), 4.0)
    assert res.hop_times_s.size == 242
    assert res.hop_times_s[0] == pytest.approx(31 / 250.0)
    assert res.hop_times_s[-1] == pytest.approx(30.0)
    assert not res.scored[:16].any()
    assert res.scored[16]
    assert float(np.mean(res.scored)) >= 0.9
    assert res.thr_on_uv == 4.0
    assert res.thr_off_uv == pytest.approx(3.28)
    assert res.duration_s == 30.0
    assert 1 <= res.n_switches <= 3                      # one transition, no flicker
    assert np.all(res.alpha_env_uv >= 0.0)


def test_too_short_session_never_scored():
    rec = generate_session(_clean_subject(44), 10.0, 45)
    res = analyze_session(rec, EngineConfig(), 4.0)
    assert res.session_status & Status.TOO_SHORT
    assert not res.scored.any()
    assert not res.alert.any()
    assert np.all((res.status_codes & int(Status.TOO_SHORT)) != 0)


def test_pop_withholds_verdict_for_hold_window():
    rec = generate_session(_clean_subject(46), 20.0, 47,
                           faults=Faults(pop_channels=(4,), pop_times_s=(10.0,),
                                         pop_amp_uv=1500.0))
    res = analyze_session(rec, EngineConfig(), 4.0)
    assert res.session_status & Status.ELECTRODE_POP
    hold = (res.hop_times_s > 10.0) & (res.hop_times_s <= 12.0)
    assert hold.any()
    assert np.all(~res.scored[hold])                     # withheld, not guessed
    assert res.status_counts()["ELECTRODE_POP"] >= 8


def test_dead_channel_flagged_and_excluded():
    rec = generate_session(_clean_subject(48), 25.0, 49,
                           faults=Faults(dead_channels=(5,)))
    res = analyze_session(rec, EngineConfig(), 4.0)
    assert res.session_status & Status.CHANNEL_OFF
    assert int(res.usable_channels.min()) == 7           # 7 of 8 scoring electrodes
    assert res.withheld_frac < 0.2                       # verdict continues
