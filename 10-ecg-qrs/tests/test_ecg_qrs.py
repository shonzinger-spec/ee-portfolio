import numpy as np
import pytest

from ecg_qrs import detect_qrs, generate_ecg


def test_synthetic_generation_is_reproducible():
    a = generate_ecg(seed=7)
    b = generate_ecg(seed=7)
    assert np.array_equal(a.voltage_mv, b.voltage_mv)
    assert np.array_equal(a.r_peaks_sample, b.r_peaks_sample)


def test_detector_finds_reference_beats_within_tolerance():
    record = generate_ecg(duration_s=12, heart_rate_bpm=90, seed=41)
    found = detect_qrs(record.voltage_mv, record.sampling_hz).r_peaks_sample
    errors = [min(abs(int(hit)-int(ref)) for hit in found) for ref in record.r_peaks_sample]
    assert len(found) >= len(record.r_peaks_sample)-1
    assert np.percentile(errors, 95) <= .15 * record.sampling_hz


@pytest.mark.parametrize("rate", [30, 220])
def test_supported_heart_rate_extremes(rate):
    record = generate_ecg(duration_s=12, heart_rate_bpm=rate, seed=9)
    found = detect_qrs(record.voltage_mv, record.sampling_hz).r_peaks_sample
    assert len(found) >= len(record.r_peaks_sample)-1


def test_rejects_invalid_signal():
    with pytest.raises(ValueError):
        detect_qrs(np.array([np.nan] * 1000), 250)


def test_rejects_invalid_sampling_configuration():
    record = generate_ecg(duration_s=5)
    with pytest.raises(ValueError):
        detect_qrs(record.voltage_mv, 30)


@pytest.mark.parametrize("mains", [50.0, 60.0])
@pytest.mark.parametrize("noise", [0.5, 1.0, 1.5])
def test_held_out_noise_and_mains_conditions(mains, noise):
    record = generate_ecg(duration_s=16, heart_rate_bpm=78, seed=200 + int(mains) + int(noise*10),
                          mains_hz=mains, noise_scale=noise)
    result = detect_qrs(record.voltage_mv, record.sampling_hz)
    hits = set(map(int, result.r_peaks_sample))
    matched = sum(any(abs(hit-int(ref)) <= 38 for hit in hits) for ref in record.r_peaks_sample)
    assert matched / len(record.r_peaks_sample) >= .90


def test_duplicate_candidates_are_refractory_limited():
    record = generate_ecg(duration_s=12, seed=610)
    result = detect_qrs(record.voltage_mv, record.sampling_hz)
    separation = np.diff(result.r_peaks_sample)
    assert np.all(separation >= int(.20 * record.sampling_hz))
