from dataclasses import replace
import math

import numpy as np
import pytest

from fall_fsm.detector import G, DetectorConfig, classify, generate_scenario

C = DetectorConfig()
NAN = float("nan")


def scenario(kind, edit=lambda d, t: None, duration=12.0, seed=40, **changes):
    config = replace(C, duration_s=duration, random_seed=seed, **changes)
    data = generate_scenario(kind, config)
    edit(data, data["time_s"])
    return classify(data, config)


def pose(data, mask, degrees, seed=1):
    """Hold still at an angle from upright."""
    noise = np.random.default_rng(seed).normal(0, .015 * G, (int(np.count_nonzero(mask)), 3))
    data["acc_m_s2"][mask] = [math.sin(math.radians(degrees)) * G, 0, math.cos(math.radians(degrees)) * G] + noise


def lie_down(at):
    return lambda d, t: pose(d, t >= at, 80)


def test_fall_reaches_alarm_in_order():
    result = scenario("fall")
    order = list(dict.fromkeys(result["state"]))
    assert order == ["MONITOR", "FREE_FALL", "IMPACT", "POST_IMPACT", "ALARM"]
    assert result["impact_time_s"] == pytest.approx(2.2, abs=.03)
    # Stillness must last 1.5 s after the impact.
    assert 1.5 <= result["alarm_time_s"] - result["impact_time_s"] < 2.1


def test_outcomes_across_random_noise():
    for seed in range(30):
        got = {kind: scenario(kind, seed=seed)["alarm"] for kind in ("fall", "near_fall", "sit_down", "walking")}
        assert got == {"fall": True, "near_fall": False, "sit_down": False, "walking": False}


@pytest.mark.parametrize("rate", [25.0, 50.0, 100.0, 200.0])
def test_outcomes_across_sample_rates(rate):
    got = {kind: scenario(kind, sample_rate_hz=rate)["alarm"] for kind in ("fall", "near_fall", "sit_down", "walking")}
    assert got == {"fall": True, "near_fall": False, "sit_down": False, "walking": False}


def test_device_drop_is_a_known_fall_like_false_positive():
    assert scenario("device_drop")["alarm"]


@pytest.mark.parametrize("bedtime", [12.0, 30.0, 60.0, 300.0])
def test_near_fall_then_lying_down_later_does_not_alarm(bedtime):
    result = scenario("near_fall", lie_down(bedtime), duration=bedtime + 30)
    assert result["impact_time_s"] is not None
    assert not result["alarm"] and result["state"][-1] == "MONITOR"


def test_unresolved_impact_expires():
    """Posture stays between the two angles, so neither rule applies until the time limit."""
    result = scenario("fall", lambda d, t: (pose(d, t >= 2.24, 38), pose(d, t >= 25, 80)), duration=40)
    states = result["state"]
    assert states[int(22.1 * 50)] == "POST_IMPACT" and states[int(22.3 * 50)] == "MONITOR"
    assert not result["alarm"]


def test_low_g_without_a_timely_impact_expires():
    def edit(d, t):
        d["acc_m_s2"][(t >= 5) & (t < 5.12)] = [0, 0, .2 * G]
        d["acc_m_s2"][int(6.2 * 50)] = [0, 0, 3.5 * G]
        lie_down(6.3)(d, t)
    result = scenario("walking", edit, duration=20)
    assert "FREE_FALL" in result["state"] and result["impact_time_s"] is None and not result["alarm"]


def test_soft_landing_is_not_an_impact():
    def edit(d, t):
        pose(d, t >= 0, 0)
        d["acc_m_s2"][(t >= 5) & (t < 5.12)] = [0, 0, .3 * G]
        lie_down(6.5)(d, t)
    assert scenario("walking", edit, duration=20)["impact_time_s"] is None


@pytest.mark.parametrize("low_g_s,entered", [(.06, False), (.08, True)])
def test_shortest_low_g_interval(low_g_s, entered):
    def edit(d, t):
        pose(d, t >= 0, 0)
        d["acc_m_s2"][(t >= 5 - 1e-6) & (t < 5 + low_g_s - 1e-6)] = [0, 0, .2 * G]
    assert ("FREE_FALL" in scenario("walking", edit)["state"]) == entered


def test_impact_by_magnitude_or_by_jerk_alone():
    assert scenario("fall", jerk_g_s=1e6)["alarm"]
    assert scenario("fall", impact_g=1e6)["alarm"]
    assert not scenario("fall", impact_g=1e6, jerk_g_s=1e6)["alarm"]


@pytest.mark.parametrize("degrees,alarm", [(30, False), (42, False), (48, True), (90, True), (150, True)])
def test_posture_change_needed(degrees, alarm):
    assert scenario("fall", lambda d, t: pose(d, t >= 2.24, degrees))["alarm"] == alarm


def test_getting_up_before_the_hold_cancels():
    result = scenario("fall", lambda d, t: pose(d, t >= 3.3, 5), duration=20)
    assert not result["alarm"] and result["state"][-1] == "MONITOR"


def test_moving_person_does_not_count_as_still_but_one_twitch_does_not_reset():
    def restless(d, t):
        d["gyro_dps"][t > 2.3, 1] += 60 * np.sin(8 * t[t > 2.3])
    assert not scenario("fall", restless)["alarm"]

    def shaking(d, t):
        d["acc_m_s2"][t > 2.3] *= (1 + .15 * np.sin(20 * t[t > 2.3]))[:, None]
    assert not scenario("fall", shaking)["alarm"]

    def twitch(d, t):
        d["gyro_dps"][(t > 2.3) & (np.arange(len(t)) % 60 == 0), 0] = 40
    assert scenario("fall", twitch)["alarm"]


def test_second_fall_after_a_near_fall_is_found():
    def edit(d, t):
        later = generate_scenario("fall", C)
        n = int(20 * 50)
        for key in ("acc_m_s2", "gyro_dps"):
            d[key][n:n + len(later["time_s"])] = later[key]
    result = scenario("near_fall", edit, duration=32)
    assert result["alarm"] and result["impact_time_s"] == pytest.approx(22.2, abs=.03)


def test_reference_follows_posture_just_before_the_fall():
    assert scenario("fall", lambda d, t: pose(d, t < .9, 90))["alarm"], "device was lying flat when switched on"


@pytest.mark.parametrize("key", ["acc_m_s2", "gyro_dps"])
def test_missing_readings_do_not_hide_a_fall(key):
    def drop(d, t):
        d[key][0] = NAN
        d[key][10] = NAN
        d[key][60::27] = NAN  # misses the single impact sample, which no detector could recover
    result = scenario("fall", drop)
    assert result["alarm"] and not result["sensor_fault"].any()


def test_lost_sensor_is_reported_and_is_not_stillness():
    def lose(d, t):
        d["acc_m_s2"][t >= 2.6] = NAN
    result = scenario("fall", lose)
    assert not result["alarm"]
    assert result["sensor_fault"][-1]
    assert result["sensor_fault"].argmax() == int(np.flatnonzero(result["sensor_fault"])[0]) == 130 + 24


def test_uneven_samples_rejected():
    data = generate_scenario("fall", C)
    data = {k: np.delete(v, 50, axis=0) for k, v in data.items()}
    with pytest.raises(ValueError):
        classify(data, C)


@pytest.mark.parametrize("bad", [dict(impact_g=NAN), dict(still_fraction=1.1), dict(upright_deg=50.0),
                                 dict(immobile_hold_s=25.0), dict(event_start_s=.5), dict(random_seed=-1)])
def test_invalid_configuration_rejected(bad):
    with pytest.raises(ValueError):
        replace(C, **bad).validate()
