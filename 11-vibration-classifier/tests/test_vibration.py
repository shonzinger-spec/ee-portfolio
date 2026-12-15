import numpy as np
import pytest
from vibration import make_dataset, classify_window, extract_features


def test_seed_reproduces_synthetic_data():
    assert np.array_equal(make_dataset(seed=4)[0][1],make_dataset(seed=4)[0][1])


@pytest.mark.parametrize("expected,signal,fs",make_dataset(seed=34))
def test_synthetic_classes(expected,signal,fs):
    predicted,features,logits=classify_window(signal,fs)
    assert predicted==expected
    assert np.isfinite(features).all()


def test_bad_window_rejected():
    with pytest.raises(ValueError):
        extract_features(np.zeros((2,100)),1000)


@pytest.mark.parametrize("seed",range(80,90))
def test_classification_over_held_out_seeds(seed):
    for expected,signal,fs in make_dataset(seed=seed,noise_std=.10):
        predicted,_,_=classify_window(signal,fs)
        assert predicted==expected
