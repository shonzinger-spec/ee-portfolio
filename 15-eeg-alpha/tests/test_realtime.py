"""Rolling RMS ring buffer and the dwell + hysteresis state machine, hand-driven."""

import numpy as np
import pytest

from eeg_alpha import AlertStateMachine, RmsConfig, RollingRms


# ---------------------------------------------------------------- RollingRms

def test_rms_constant_and_sine_hand_computed():
    """RMS(3 uV const) = 3; RMS of a 2 uV-peak sine over two whole cycles is
    A/sqrt(2) = sqrt(2) exactly (sum of sin^2 over a uniform phase set = n/2)."""
    ring = RollingRms(1, 10)
    ring.push(np.full((10, 1), 3.0))
    assert float(ring.value()[0]) == pytest.approx(3.0, abs=1e-12)
    ring2 = RollingRms(1, 20)
    t = np.arange(20) / 20.0
    ring2.push((2.0 * np.sin(2.0 * np.pi * 2.0 * t))[:, None])
    assert float(ring2.value()[0]) == pytest.approx(np.sqrt(2.0), abs=1e-9)


def test_ring_counts_only_valid_samples_then_slides():
    """value() covers only what was pushed; the ring then slides forward.
    push [3,4] -> rms sqrt(12.5) over 2 samples; after 8 zeros (window full)
    -> sqrt(25/10); one more zero pushes the 3 out -> sqrt(16/10); a second
    one pushes the 4 out too -> 0."""
    ring = RollingRms(1, 10)
    ring.push(np.array([[3.0], [4.0]]))
    assert ring.filled_samples == 2
    assert float(ring.value()[0]) == pytest.approx(np.sqrt(12.5), abs=1e-12)
    ring.push(np.zeros((8, 1)))
    assert ring.filled_samples == 10
    assert float(ring.value()[0]) == pytest.approx(np.sqrt(25.0 / 10.0), abs=1e-12)
    ring.push(np.zeros((1, 1)))
    assert float(ring.value()[0]) == pytest.approx(np.sqrt(16.0 / 10.0), abs=1e-12)
    ring.push(np.zeros((1, 1)))
    assert float(ring.value()[0]) == 0.0                 # both real samples aged out


def test_ring_wraps_and_large_block_replaces():
    """A push crossing the ring end wraps; a push at least as long as the window
    keeps exactly its last `window` samples. [1,2,3] then [4,5,6] in a window of
    4 must hold {3,4,5,6}: rms = sqrt(86/4); then [0..5] keeps {2,3,4,5}."""
    ring = RollingRms(1, 4)
    ring.push(np.array([[1.0], [2.0], [3.0]]))
    assert float(ring.value()[0]) == pytest.approx(np.sqrt(14.0 / 3.0), abs=1e-12)
    ring.push(np.array([[4.0], [5.0], [6.0]]))
    assert ring.filled_samples == 4
    assert float(ring.value()[0]) == pytest.approx(np.sqrt(86.0 / 4.0), abs=1e-12)
    ring.push(np.arange(6, dtype=float)[:, None])
    assert float(ring.value()[0]) == pytest.approx(np.sqrt((4 + 9 + 16 + 25) / 4.0),
                                                   abs=1e-12)
    assert ring.window_size == 4


def test_ring_and_config_validation():
    with pytest.raises(ValueError):
        RollingRms(0, 10)
    with pytest.raises(ValueError):
        RollingRms(1, 0)
    ring = RollingRms(2, 4)
    with pytest.raises(ValueError):
        ring.push(np.zeros((4, 3)))                       # channel mismatch
    with pytest.raises(ValueError):
        ring.push(np.zeros(4))                            # must be 2-D
    with pytest.raises(ValueError):
        RmsConfig(rms_window_s=0.01)
    with pytest.raises(ValueError):
        RmsConfig(rms_window_s=6.0)
    with pytest.raises(ValueError):
        RmsConfig(rms_hop_s=1.0, rms_window_s=0.5)
    with pytest.raises(ValueError):
        RmsConfig(tau_filter_s=-1.0)
    with pytest.raises(ValueError):
        RmsConfig().window_samples(0.0)


def test_rms_config_grid_and_latency_budget():
    cfg = RmsConfig()
    assert cfg.window_samples(250.0) == 125               # 0.5 s x 250 Hz
    assert cfg.window_samples(500.0) == 250
    assert cfg.window_samples(1.0) == 4                   # floor at 4 samples
    # equation (17): 3 x tau + window + dwell, hand-summed
    assert RmsConfig(rms_window_s=0.5, tau_filter_s=0.4).latency_budget_s(1.0) \
        == pytest.approx(2.7, abs=1e-12)
    with pytest.raises(ValueError):
        cfg.latency_budget_s(-1.0)


# ---------------------------------------------------------- AlertStateMachine

def _drive(sm, envs, thr_on=5.0, thr_off=4.1):
    return [sm.update(e, thr_on, thr_off, True) for e in envs]


def test_dwell_requires_persistence_before_engage():
    """8 hops above thr_on (1.0 s dwell at 0.125 s hop) engage on the 8th; 7 do
    not. engage_times_s records the hop index x hop (0.875 s for index 7)."""
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    outs = _drive(sm, [6.0] * 7)
    assert not any(outs)
    assert _drive(sm, [6.0]) == [True]
    assert sm.engage_times_s == [pytest.approx(0.875)]
    assert sm.switch_count == 1


def test_hysteresis_holds_between_thresholds():
    """While alerted, an envelope between thr_off and thr_on keeps the alert ON
    indefinitely; exactly AT thr_off is not 'below' (strict comparison)."""
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    _drive(sm, [6.0] * 8)
    assert _drive(sm, [4.5] * 50) == [True] * 50
    assert _drive(sm, [4.1]) == [True]                    # == thr_off: still ON


def test_release_after_release_dwell():
    """One hop below thr_off stays ON (1 < 2 release hops); the second releases.
    Release requires persistence in both directions."""
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    _drive(sm, [6.0] * 8)
    assert _drive(sm, [4.0]) == [True]
    assert _drive(sm, [4.0]) == [False]
    assert sm.switch_count == 2
    assert sm.release_times_s == [pytest.approx(9 * 0.125)]   # hop index 9


def test_unscored_hop_resets_and_clears():
    """An unscored hop (quality gate / settle) clears the alert at once and
    resets both dwell counters: re-engaging takes the full 8 hops again."""
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    _drive(sm, [6.0] * 8)
    assert sm.update(6.0, 5.0, 4.1, False) is False
    assert sm.switch_count == 2
    assert _drive(sm, [6.0] * 2) == [False, False]        # counter started over
    assert _drive(sm, [6.0] * 6) == [False] * 5 + [True]


def test_short_blip_never_alerts_and_strict_thresholds():
    """4 hops above then gone: no alert, no switch. Exactly AT thr_on is not
    'above' (env > thr_on is strict), so 5.0 with thr_on 5.0 never engages."""
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    assert _drive(sm, [6.0] * 4 + [3.0] * 10) == [False] * 14
    assert sm.switch_count == 0
    sm2 = AlertStateMachine(1.0, 0.25, 0.125)
    assert _drive(sm2, [5.0] * 12) == [False] * 12


def test_state_machine_validation():
    sm = AlertStateMachine(1.0, 0.25, 0.125)
    with pytest.raises(ValueError):
        sm.update(6.0, 5.0, 6.0, True)                    # thr_off > thr_on
    with pytest.raises(ValueError):
        AlertStateMachine(-1.0, 0.25, 0.125)
    with pytest.raises(ValueError):
        AlertStateMachine(1.0, -0.25, 0.125)
    with pytest.raises(ValueError):
        AlertStateMachine(1.0, 0.25, 0.0)
