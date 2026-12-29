import numpy as np
import pytest
from vibration import make_dataset, classify_window, extract_features

FS=2048.0
T=np.arange(4096)/FS


def noise(std=.12,seed=0):
    return np.random.default_rng(seed).normal(0,std,(3,4096))


def tone(hz,amplitude):
    return amplitude*np.sin(2*np.pi*hz*T+.3)


def impacts(resonance_hz,rate_hz=72):
    return .75*np.sin(2*np.pi*resonance_hz*T)*np.maximum(0,np.sin(2*np.pi*rate_hz*T))**10


def label(x,**kwargs):
    return classify_window(x,FS,**kwargs)[0]


def test_seed_reproduces_synthetic_data():
    assert np.array_equal(make_dataset(seed=4)[0][1],make_dataset(seed=4)[0][1])


@pytest.mark.parametrize("expected,signal,fs",make_dataset(seed=34))
def test_synthetic_classes(expected,signal,fs):
    predicted,features,scores=classify_window(signal,fs)
    assert predicted==expected
    assert np.isfinite(features).all() and scores.sum()==1


def test_bad_windows_rejected():
    with pytest.raises(ValueError):
        extract_features(np.zeros((2,100)),2048)
    with pytest.raises(ValueError):
        extract_features(np.ones((3,4096)),512)          # cannot carry the impact band
    with pytest.raises(ValueError):
        extract_features(np.ones((3,256)),2048)          # three revolutions
    with pytest.raises(ValueError):
        make_dataset(sample_rate_hz=512)


@pytest.mark.parametrize("seed",range(80,90))
def test_classification_over_other_seeds(seed):
    for expected,signal,fs in make_dataset(seed=seed,noise_std=.10):
        assert classify_window(signal,fs)[0]==expected


def test_small_shaft_tone_is_normal():
    x=noise(.02); x[0]+=tone(24,.02)
    assert label(x)=="normal"


@pytest.mark.parametrize("shaft",[15,17,24,30,36])
def test_faults_follow_shaft_speed(shaft):
    x=noise(); x[0]+=tone(shaft,.85)
    assert label(x,shaft_hz=shaft)=="imbalance"
    x=noise(); x[0]+=tone(2*shaft,.4); x[1]+=tone(2*shaft,.4)
    assert label(x,shaft_hz=shaft)=="misalignment"


def test_two_percent_speed_error_is_tolerated():
    x=noise(); x[0]+=tone(24.48,.85)
    assert label(x)=="imbalance"


def test_unexplained_tone_and_silent_sensor_are_unknown():
    x=noise(); x[0]+=tone(33,.85)
    assert label(x)=="unknown"
    assert label(np.zeros((3,4096)))=="unknown"
    x=noise(); x[2]=0
    assert label(x)=="unknown"


@pytest.mark.parametrize("resonance",[300,380,600,850])
def test_impacts_found_at_any_resonance(resonance):
    x=noise(); x[1]+=impacts(resonance)
    predicted,features,_=classify_window(x,FS)
    assert predicted=="outer_race_fault"
    assert features[6]==pytest.approx(72,abs=.5)


def test_bearing_fault_takes_priority_over_imbalance():
    x=noise(); x[0]+=tone(24,.85); x[1]+=impacts(380)
    assert label(x)=="outer_race_fault"
