"""Quality gates on constructed rings: blink contamination, flat/rail/amplitude,
impedance drift, and the pop detector's isolation rule."""

import numpy as np
import pytest

from eeg_alpha import (AMP_MAX_STD_UV, BLINK_DETECT_UV, DRIFT_PP_UV, FLAT_STD_UV,
                       FULL_SCALE_UV, POP_ISOLATION_RATIO, POP_JUMP_UV,
                       blink_indicator, contamination_fraction,
                       drifting_channels, flat_channels, out_of_range_channels,
                       pop_isolated_jumps, pop_jump_uv, rail_fractions,
                       saturated_channels)
from eeg_alpha.quality import drift_pp_uv

FS = 250.0


def test_blink_indicator_and_contamination_hand_computed():
    """A 150 uV frontal transient crosses BLINK_DETECT_UV = 65; a 10 uV alpha
    tone never does; 50 marked samples out of 500 give exactly 0.1."""
    env = 150.0 * np.exp(-0.5 * ((np.arange(500) / 250.0 - 1.0) / 0.09) ** 2)
    ind = blink_indicator(env, BLINK_DETECT_UV)
    assert ind[230:270].all()
    assert not ind[:150].any()
    quiet = blink_indicator(10.0 * np.sin(2.0 * np.pi * 10.0 * np.arange(500) / 250.0),
                            BLINK_DETECT_UV)
    assert not quiet.any()
    mixed = np.zeros(500, dtype=bool)
    mixed[100:150] = True
    assert contamination_fraction(mixed) == pytest.approx(0.1, abs=1e-12)
    assert contamination_fraction(np.zeros(0, dtype=bool)) == 0.0
    with pytest.raises(ValueError):
        blink_indicator(np.zeros(0))
    with pytest.raises(ValueError):
        blink_indicator(env, 0.0)


def test_flat_channel_gate():
    rng = np.random.default_rng(5)
    live = rng.normal(0.0, 12.0, (250, 7))
    ring = np.hstack([live, np.zeros((250, 1))])
    flat = flat_channels(ring, FLAT_STD_UV)
    assert flat[-1]
    assert not flat[:-1].any()
    with pytest.raises(ValueError):
        flat_channels(np.ones((4, 8)))                    # ring needs >= 8 rows
    with pytest.raises(ValueError):
        flat_channels(ring, 0.0)


def test_rail_fractions_and_saturation_gate():
    rng = np.random.default_rng(6)
    ring = np.zeros((8, 3))
    ring[:, 0] = FULL_SCALE_UV                            # fully pinned
    ring[:6, 1] = FULL_SCALE_UV                           # 6 of 8 samples pinned
    ring[:, 2] = rng.normal(0.0, 12.0, 8)
    frac = rail_fractions(ring, FULL_SCALE_UV)
    assert frac[0] == pytest.approx(1.0)
    assert frac[1] == pytest.approx(0.75)
    assert frac[2] == 0.0
    assert not saturated_channels(ring, FULL_SCALE_UV, 0.75)[1]   # 0.75 not > 0.75
    assert saturated_channels(ring, FULL_SCALE_UV, 0.74)[1]
    with pytest.raises(ValueError):
        saturated_channels(ring, FULL_SCALE_UV, 1.0)
    with pytest.raises(ValueError):
        rail_fractions(ring, 0.0)


def test_drift_gate_ramp_fires_alpha_does_not():
    """A 1500 uV/60 s ramp gives a 5 s peak-to-peak of 1500 x 5/60 = 125 uV
    (> DRIFT_PP_UV = 70); a constant channel stays at 0."""
    t = np.arange(1250) / FS                              # 5 s window
    ramp = (1500.0 * t / 60.0)[:, None]
    assert drift_pp_uv(np.hstack([ramp, np.zeros((1250, 1))]))[0] == \
        pytest.approx(1500.0 * (1249 / 250.0) / 60.0, abs=1e-9)   # 124.9 uV
    assert drifting_channels(np.hstack([ramp, np.zeros((1250, 1))]), DRIFT_PP_UV)[0]
    assert not drifting_channels(np.hstack([ramp, np.zeros((1250, 1))]),
                                 DRIFT_PP_UV)[1]
    const = np.full((16, 2), 3.3)
    assert not drifting_channels(const, DRIFT_PP_UV).any()
    with pytest.raises(ValueError):
        drifting_channels(ramp, 0.0)
    with pytest.raises(ValueError):
        drift_pp_uv(np.ones((4, 2)))


def test_amplitude_range_gate():
    rng = np.random.default_rng(8)
    big = rng.normal(0.0, 500.0, (250, 1))
    calm = rng.normal(0.0, 12.0, (250, 1))
    assert out_of_range_channels(np.hstack([big, calm]), AMP_MAX_STD_UV)[0]
    assert not out_of_range_channels(np.hstack([big, calm]), AMP_MAX_STD_UV)[1]
    with pytest.raises(ValueError):
        out_of_range_channels(big, 0.0)


def test_pop_jump_uv_hand_computed_sine_step():
    """max |x[n]-x[n-1]| of a 250 uV 50 Hz sine sampled at 250 Hz is
    2A sin(pi f / fs) = 500 sin(pi/5) = 293.89 uV; a 1500 uV step scores 1500."""
    t = np.arange(32) / FS
    sine = (250.0 * np.sin(2.0 * np.pi * 50.0 * t))[:, None] * np.ones((1, 2))
    assert float(pop_jump_uv(sine)[0]) == pytest.approx(500.0 * np.sin(np.pi / 5.0),
                                                        abs=0.5)
    step = np.zeros((32, 2))
    step[16:, 0] = 1500.0
    assert float(pop_jump_uv(step)[0]) == pytest.approx(1500.0, abs=1e-9)
    assert float(pop_jump_uv(step)[1]) == 0.0
    with pytest.raises(ValueError):
        pop_jump_uv(np.ones((1, 2)))


def test_pop_isolation_rejects_mains_and_blink_accepts_step():
    """The isolation rule: mains jumps are ~293.9 uV against a ~237.8 uV median
    (ratio 1.24 < 6) so no pop fires; a blink's slope stays below POP_JUMP_UV;
    a one-sample 1500 uV step against a ~0 uV median fires."""
    t = np.arange(32) / FS
    sine = (250.0 * np.sin(2.0 * np.pi * 50.0 * t))[:, None] * np.ones((1, 10))
    jumps = np.abs(np.diff(sine[:, 0]))
    assert float(np.max(jumps)) == pytest.approx(293.89, abs=0.5)
    assert float(np.median(jumps)) == pytest.approx(237.76, abs=1.0)
    assert not pop_isolated_jumps(sine, POP_JUMP_UV).any()

    blink = (-215.0 * np.exp(-0.5 * ((t - 0.06) / 0.09) ** 2))[:, None]
    assert not pop_isolated_jumps(blink, POP_JUMP_UV).any()

    step = np.zeros((32, 2))
    step[16:, 0] = 1500.0
    assert pop_isolated_jumps(step, POP_JUMP_UV)[0]
    # a jump above the absolute limit but below the isolation ratio is no pop
    block = 100.0 * np.sin(2.0 * np.pi * 50.0 * t)[:, None] * np.ones((1, 2))
    assert float(pop_jump_uv(block)[0]) > 100.0           # above absolute limit
    assert not pop_isolated_jumps(block, POP_JUMP_UV).any()  # but not isolated
    with pytest.raises(ValueError):
        pop_isolated_jumps(np.ones((2, 2)), POP_JUMP_UV)  # needs >= 4 samples
    with pytest.raises(ValueError):
        pop_isolated_jumps(np.ones((4, 2)), 0.0)
    assert pop_isolated_jumps(step, POP_JUMP_UV,
                              isolation_ratio=POP_ISOLATION_RATIO)[0]
