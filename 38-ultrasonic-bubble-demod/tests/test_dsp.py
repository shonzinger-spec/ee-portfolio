import numpy as np

from bubble_demod.dsp import DetectorConfig, detect, generate_signal, iq_demodulate


def run(config):
    _, raw = generate_signal(config)
    features = iq_demodulate(raw, config)
    return features, detect(features, config)


def test_bubble_event_is_detected_in_amplitude_phase_features():
    config = DetectorConfig()
    features, result = run(config)
    assert result["first_alarm_s"] is not None
    assert config.bubble_start_s <= result["first_alarm_s"] < config.bubble_start_s + 0.001
    assert np.min(features["amplitude"][(features["time_s"] >= config.bubble_start_s) &
              (features["time_s"] < config.bubble_start_s + config.bubble_duration_s)]) < 0.2
    assert np.max(result["phase_z"]) > config.z_threshold


def test_quiet_record_does_not_alarm():
    config = DetectorConfig(bubble_start_s=None)
    _, result = run(config)
    assert result["first_alarm_s"] is None
    assert not result["alarm"].any()


def test_invalid_noncoherent_sample_rate_rejected():
    config = DetectorConfig(sample_rate_hz=7_500_000)
    try:
        generate_signal(config)
    except ValueError as exc:
        assert "integer" in str(exc)
    else:
        raise AssertionError("noncoherent sampling ratio was accepted")
