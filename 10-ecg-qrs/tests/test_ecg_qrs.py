import numpy as np
import pytest

from ecg_qrs import DetectorConfig, detect_qrs, generate_ecg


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


def ecg_with_weak_beats(weak_mv, seed=2):
    """Beats every 0.8 s; every fourth has a reduced QRS. No P wave, T wave unchanged."""
    fs, n = 250, 5000
    signal = np.random.default_rng(seed).normal(0, .025, n)
    beats = np.arange(200, 4800, 200)
    for k, r in enumerate(beats):
        scale = weak_mv if k % 4 == 3 else 1.0
        for offset, amplitude, width in ((-.025, -.18, .010), (0, 1.0, .012), (.030, -.25, .012)):
            signal += scale*amplitude*np.exp(-.5*(((np.arange(n)-r)/fs-offset)/width)**2)
        signal += .3*np.exp(-.5*(((np.arange(n)-r)/fs-.28)/.085)**2)
    return signal, beats


@pytest.mark.parametrize("weak_mv", [.3, .4, .6])
def test_search_back_recovers_weak_beats_without_extras(weak_mv):
    signal, beats = ecg_with_weak_beats(weak_mv)
    found = detect_qrs(signal, 250.).r_peaks_sample
    assert len(found) == len(beats)
    assert np.max(np.abs(found-beats)) <= 3


@pytest.mark.parametrize("seed", range(5))
def test_noise_without_beats_gives_no_detections(seed):
    noise = np.random.default_rng(seed).normal(0, .025, 5000)
    assert len(detect_qrs(noise, 250.).r_peaks_sample) == 0


@pytest.mark.parametrize("weak", [False, True])
def test_decisions_do_not_depend_on_later_samples(weak):
    signal = ecg_with_weak_beats(.35)[0] if weak else generate_ecg(seed=3).voltage_mv
    full = detect_qrs(signal, 250.)
    assert np.all(full.decision_sample >= 249)
    for cut in (250, 700, 1733, 3001):
        future_changed = signal.copy()
        future_changed[cut:] = np.random.default_rng(cut).normal(0, 2, len(signal)-cut)
        other = detect_qrs(future_changed, 250.)
        known = full.decision_sample < cut
        assert np.array_equal(full.r_peaks_sample[known], other.r_peaks_sample[other.decision_sample < cut])


def test_refractory_period_prevents_double_counting():
    record = generate_ecg(seed=5)
    beats = len(record.r_peaks_sample)
    assert len(detect_qrs(record.voltage_mv, 250.).r_peaks_sample) == beats
    assert len(detect_qrs(record.voltage_mv, 250., DetectorConfig(refractory_ms=4)).r_peaks_sample) > 2*beats
