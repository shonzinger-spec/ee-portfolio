from dataclasses import replace

import numpy as np
import pytest

from bubble_demod.dsp import DetectorConfig, detect, generate_signal, iq_demodulate

C = DetectorConfig()
QUIET = replace(C, bubble_start_s=None)
TIME = np.arange(int(C.duration_s * C.sample_rate_hz)) / C.sample_rate_hz


def received(amplitude=1.0, phase=0.0, noise=.02, seed=1):
    rng = np.random.default_rng(seed)
    return amplitude * np.cos(2 * np.pi * C.carrier_hz * TIME + phase) + .05 + rng.normal(0, noise, len(TIME))


def analyse(raw, config=C):
    return detect(iq_demodulate(raw, config), config)


def between(start, end, inside, outside=1.0):
    return np.where((TIME >= start) & (TIME < end), inside, outside)


def test_demodulator_recovers_amplitude_and_signed_phase():
    for amplitude, phase in ((1.0, .65), (.3, -1.2), (.08, 3.0)):
        f = iq_demodulate(received(amplitude, phase, noise=0))
        np.testing.assert_allclose(f["amplitude"], amplitude, atol=1e-9)
        np.testing.assert_allclose(f["phase_rad"], phase, atol=1e-8)


def test_bubble_alarm_timing_and_clearing():
    r = analyse(generate_signal(C)[1])
    assert r["reference_ok"]
    # Five 0.1 ms blocks must be received before the alarm sounds.
    assert r["first_alarm_s"] == pytest.approx(.0905, abs=2e-6)
    on = np.flatnonzero(r["alarm"]) / C.carrier_hz
    assert on[0] == pytest.approx(r["first_alarm_s"])
    assert on[-1] == pytest.approx(.1005, abs=2e-4)
    assert r["alarm_s"] == pytest.approx(.01, abs=2e-4)


@pytest.mark.parametrize("ratio,phase,found", [
    (.90, 0, True), (.93, 0, True), (1.0, .65, True), (1.0, -.2, True), (.97, 0, False), (1.0, .05, False)])
def test_smallest_detected_change(ratio, phase, found):
    r = analyse(received(between(.09, .10, ratio), between(.09, .10, phase, 0.0)))
    assert (r["first_alarm_s"] is not None) == found


def test_quiet_records_do_not_alarm():
    for seed in range(8):
        assert not analyse(generate_signal(replace(QUIET, random_seed=seed))[1])["alarm"].any()
    noisy = replace(QUIET, noise_std=.2)
    assert not analyse(generate_signal(noisy)[1], noisy)["alarm"].any()


def test_air_already_in_the_line_at_start_alarms_at_once():
    r = analyse(received(.08, .65))
    assert not r["reference_ok"]
    assert r["first_alarm_s"] == pytest.approx(.0005) and r["first_cause"] == 2
    assert r["alarm"][500:].all()


def test_bubble_after_the_line_clears_is_still_found():
    r = analyse(received(np.where(TIME < .08, .08, between(.12, .13, .08))))
    on = r["alarm"]
    ms = lambda t: int(t * C.carrier_hz)
    assert on[ms(.05)] and not on[ms(.10)] and on[ms(.125)] and not on[ms(.15)]


@pytest.mark.parametrize("signal", [np.zeros(len(TIME)), np.full(len(TIME), np.nan), received(0.0), received(2.0)])
def test_dead_or_wrong_signal_from_the_start_alarms(signal):
    r = analyse(signal)
    assert not r["reference_ok"] and r["first_alarm_s"] == pytest.approx(.0005)


def test_signal_lost_part_way_alarms():
    for lost in (np.nan, 0.0):
        r = analyse(np.where(TIME >= .1, lost, received()))
        assert r["first_alarm_s"] == pytest.approx(.1005, abs=2e-6)
        assert r["first_cause"] == (3 if np.isnan(lost) else 2)
        assert r["alarm"][101_000:].all()


def test_signal_lost_during_the_baseline_alarms():
    r = analyse(np.where(TIME >= .03, np.nan, received()))
    assert r["first_alarm_s"] == pytest.approx(.0305, abs=2e-6)


def test_a_few_missing_samples_are_tolerated():
    raw = generate_signal(C)[1].copy()
    raw[::5000] = np.nan
    r = analyse(raw)
    assert r["first_alarm_s"] == pytest.approx(.0905, abs=2e-6)


@pytest.mark.parametrize("microseconds", [1, 3, 10, 100, 300])
def test_short_interference_does_not_alarm(microseconds):
    raw = received()
    start = int(.1 * C.sample_rate_hz)
    burst = np.random.default_rng(0).choice([-1.0, 1.0], microseconds * 8)
    raw[start:start + len(burst)] += burst
    raw[start:start + len(burst)] -= 1.0 * np.cos(2 * np.pi * C.carrier_hz * TIME[start:start + len(burst)])
    assert not analyse(raw)["alarm"].any()


def test_slow_drift_is_followed_but_cannot_hide_a_large_loss():
    share = TIME / TIME[-1]
    assert not analyse(received(1 - .05 * share))["alarm"].any()
    assert not analyse(received(1 - .10 * share))["alarm"].any()
    assert not analyse(received(1.0, .2 * share))["alarm"].any()
    slow = replace(C, reference_tau_s=.01)
    r = analyse(received(1 - .4 * share), slow)
    assert r["first_cause"] == 2, "a slow loss still reaches the fixed fluid limit"
    assert r["first_alarm_s"] == pytest.approx(.12, abs=.002)


def test_slowly_growing_air_is_not_absorbed_by_the_reference():
    r = analyse(received(1 - .12 * np.clip((TIME - .04) / .12, 0, 1)))
    assert r["first_cause"] == 1 and r["first_alarm_s"] < .13


def test_reference_does_not_learn_a_long_bubble():
    r = analyse(received(between(.06, .16, .9)))
    assert r["alarm"][61_000:].all()


@pytest.mark.parametrize("bad", [
    dict(sample_rate_hz=7_500_000), dict(min_consecutive=0), dict(min_consecutive=2.5), dict(z_threshold=float("nan")),
    dict(fluid_amplitude=0), dict(fluid_amplitude_tolerance=1.0), dict(min_amplitude_drop=.4),
    dict(decision_block_s=.01), dict(bubble_start_s=.01)])
def test_invalid_configuration_rejected(bad):
    with pytest.raises(ValueError):
        replace(C, **bad).validate()
