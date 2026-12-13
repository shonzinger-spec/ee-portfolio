"""Brain-state model: 10-20 geometry gains (hand-evaluated exponentials),
schedule construction, subject validation and the drowsiness transform."""

import numpy as np
import pytest

from eeg_alpha import (CHANNEL_LABELS, DROWSY_ALPHA_MULT, DROWSY_THETA_MULT,
                       IFCN_BANDS_HZ, SCORING_CHANNELS, State, Subject,
                       blink_spread_gains, build_schedule, drowsy_subject,
                       posterior_alpha_gains, relax_blocks, sample_subject,
                       schedule_state_per_sample, scoring_weights,
                       validate_subject)
from eeg_alpha.physiology import channel_xy


def test_ifcn_band_naming_shape():
    """Band NAMES follow the IFCN convention (shape only): the analyzer's 8-12 Hz
    passband sits inside the IFCN alpha band with 1 Hz guard to theta and beta."""
    assert IFCN_BANDS_HZ["delta"] == (0.5, 4.0)
    assert IFCN_BANDS_HZ["theta"] == (4.0, 8.0)
    assert IFCN_BANDS_HZ["alpha"] == (8.0, 13.0)
    assert IFCN_BANDS_HZ["beta"] == (13.0, 30.0)


def test_posterior_alpha_gains_hand_computed():
    """Equation (2): gain = exp(-d_inion / 0.55), normalised at O1. Hand values:
    O1 d = hypot(0.25, 0.15) = 0.2915; F3 d = hypot(0.55, 1.425) = 1.5275;
    gain_F3 = exp(-(1.5275-0.2915)/0.55) = exp(-2.2473) = 0.1057."""
    g = posterior_alpha_gains()
    assert g.shape == (10,)
    i = {c: CHANNEL_LABELS.index(c) for c in CHANNEL_LABELS}
    assert g[i["O1"]] == pytest.approx(1.0, abs=1e-12)
    assert g[i["O2"]] == pytest.approx(1.0, abs=1e-12)
    assert g[i["F3"]] == pytest.approx(0.1057, abs=0.002)
    assert g[i["P3"]] == pytest.approx(0.3999, abs=0.002)
    assert g[i["C3"]] == pytest.approx(0.1563, abs=0.002)
    assert g[i["FP1"]] == pytest.approx(0.0570, abs=0.002)
    # Berger topography ordering
    assert g[i["O1"]] > g[i["P3"]] > g[i["C3"]] > g[i["F3"]] > g[i["FP1"]]


def test_blink_spread_gains_hand_computed():
    """Equation (3): d = |y - y_eye| + 0.5|x - x_eye|, gain = exp(-(d-d_FP)/0.45).
    Hand: d_FP = 0.275; F3 d = 0.85 -> exp(-1.2778) = 0.2787; O1 d = 1.975 ->
    exp(-3.7778) = 0.0228 - blinks spread frontally, not occipitally."""
    g = blink_spread_gains()
    i = {c: CHANNEL_LABELS.index(c) for c in CHANNEL_LABELS}
    assert g[i["FP1"]] == pytest.approx(1.0, abs=1e-12)
    assert g[i["FP2"]] == pytest.approx(1.0, abs=1e-12)
    assert g[i["F3"]] == pytest.approx(0.2787, abs=0.002)
    assert g[i["C3"]] == pytest.approx(0.0776, abs=0.002)
    assert g[i["O1"]] == pytest.approx(0.0228, abs=0.002)
    assert g[i["FP1"]] > g[i["F3"]] > g[i["C3"]] > g[i["O1"]]


def test_scoring_weights_sum_and_exclusion():
    w = scoring_weights()
    assert w.shape == (len(SCORING_CHANNELS),)
    assert float(np.sum(w)) == pytest.approx(1.0, abs=1e-12)
    idx = [CHANNEL_LABELS.index(c) for c in SCORING_CHANNELS]
    gains = posterior_alpha_gains()[idx]
    assert float(w[CHANNEL_LABELS.index("O1") - 2]) > 0          # O1 present
    assert np.all(w == gains / gains.sum())                      # proportional
    assert w[idx.index(CHANNEL_LABELS.index("O1"))] == max(w)    # occipital dominant


def test_build_schedule_hand():
    """45 s with 12/20 s blocks: open 0-12, relax 12-32, open 32-44, relax
    truncated 44-45. Starting closed flips the phase."""
    s = build_schedule(45.0)
    assert [(st.name, t0, t1) for st, t0, t1 in s] == [
        ("EYES_OPEN", 0.0, 12.0), ("RELAX", 12.0, 32.0),
        ("EYES_OPEN", 32.0, 44.0), ("RELAX", 44.0, 45.0)]
    s2 = build_schedule(45.0, start_open=False)
    assert s2[0][0] is State.RELAX and s2[0][2] == 20.0
    with pytest.raises(ValueError):
        build_schedule(0.0)
    with pytest.raises(ValueError):
        build_schedule(10.0, open_block_s=0.0)


def test_schedule_per_sample_and_relax_blocks():
    sched = build_schedule(30.0)                          # open 0-12, relax 12-30
    codes = schedule_state_per_sample(sched, 30.0, 250.0)
    assert codes.size == 7500
    assert codes[0] == int(State.EYES_OPEN)
    assert codes[2999] == int(State.EYES_OPEN)            # t = 11.996 s
    assert codes[3000] == int(State.RELAX)
    assert int(np.sum(codes == int(State.EYES_OPEN))) == 3000
    assert int(np.sum(codes == int(State.RELAX))) == 4500
    assert relax_blocks(sched) == [(12.0, 30.0)]
    assert relax_blocks(build_schedule(45.0)) == [(12.0, 32.0), (44.0, 45.0)]


def test_validate_subject_rejects_out_of_range():
    assert validate_subject(Subject()) is not None        # defaults are valid
    bad = [
        dict(alpha_rms_open_uv=0.1),                      # below 0.5
        dict(reactivity_ratio=20.0),                      # above 8
        dict(blink_sigma_s=0.5),                          # above 0.30
        dict(theta_rms_f_uv=40.0),                        # above 30
        dict(background_rms_uv=0.1),                      # below 0.5
        dict(noise_sd_uv=0.01),                           # below 0.05
        dict(blink_amplitude_uv=2000.0),                  # above 1000
    ]
    for kwargs in bad:
        with pytest.raises(ValueError):
            validate_subject(Subject(**kwargs))


def test_drowsy_transform_and_subject_properties():
    rng = np.random.default_rng(2)
    subject = sample_subject(rng)
    drowsy = drowsy_subject(subject)
    assert drowsy.theta_rms_f_uv == pytest.approx(
        subject.theta_rms_f_uv * DROWSY_THETA_MULT)
    assert drowsy.reactivity_ratio == pytest.approx(
        subject.reactivity_ratio * DROWSY_ALPHA_MULT)
    assert drowsy.alpha_rms_open_uv == subject.alpha_rms_open_uv
    assert drowsy.blink_amplitude_uv == subject.blink_amplitude_uv
    # reactivity property and closed-eye blink rate
    assert subject.alpha_rms_relax_uv == pytest.approx(
        subject.reactivity_ratio * subject.alpha_rms_open_uv)
    assert Subject().blink_rate_per_min_closed == pytest.approx(12.0 * 0.35)
    assert subject.alpha_rms_relax_uv < subject.reactivity_ratio * 8.0


def test_channel_xy_validation():
    x, y = channel_xy("O1")
    assert (x, y) == (-0.25, -0.85)
    with pytest.raises(ValueError):
        channel_xy("T3")                                  # not in the 10-20 subset
