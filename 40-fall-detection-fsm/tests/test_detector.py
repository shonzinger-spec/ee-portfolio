from fall_fsm.detector import DetectorConfig, classify, generate_scenario


def detect(name):
    config = DetectorConfig()
    return classify(generate_scenario(name, config), config)


def test_fall_sequence_reaches_alarm_after_impact_and_immobility():
    result = detect("fall")
    assert result["alarm"]
    states = set(result["state"])
    assert {"FREE_FALL", "IMPACT", "POST_IMPACT", "ALARM"} <= states
    assert result["impact_time_s"] is not None
    assert result["alarm_time_s"] > result["impact_time_s"]


def test_near_fall_recovery_does_not_alarm():
    result = detect("near_fall")
    assert not result["alarm"]


def test_daily_activity_without_freefall_or_impact_does_not_alarm():
    assert not detect("walking")["alarm"]
    assert not detect("sit_down")["alarm"]


def test_device_drop_is_a_known_fall_like_false_positive():
    assert detect("device_drop")["alarm"]
