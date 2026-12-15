from dataclasses import replace
import numpy as np
import pytest
from relay.model import Config,detect_islanding,simulate_case

def test_matched_load_is_detected_within_two_seconds_by_active_response():
    c=Config();s=simulate_case(True,4,c,seed=4);r=detect_islanding(s,c)
    assert np.max(np.abs(s["frequency_hz"]-c.nominal_frequency_hz))<c.passive_frequency_limit_hz
    assert np.all((s["voltage_pu"]>=c.passive_voltage_min_pu)&(s["voltage_pu"]<=c.passive_voltage_max_pu))
    assert r["trip"][-1] and r["trip_cause"][-1]==2
    assert r["trip_time_s"]<=2.0

def test_stiff_grid_case_does_not_nuisance_trip():
    c=Config();s=simulate_case(False,10,c,seed=15);r=detect_islanding(s,c)
    assert not r["trip"][-1]

def test_insufficient_dither_does_not_claim_active_detection():
    c=replace(Config(),frequency_shift_amplitude_hz=1e-5,reactive_dither_pu=1e-5)
    s=simulate_case(True,4,c,seed=3);r=detect_islanding(s,c)
    assert not r["trip"][-1]

def test_passive_trip_latches_and_is_reported():
    c=Config();n=100;t=np.arange(n)*c.sample_period_s
    s={"time_s":t,"frequency_hz":np.full(n,61.),"voltage_pu":np.ones(n),
       "frequency_dither_hz":np.zeros(n),"reactive_dither_pu":np.zeros(n)}
    r=detect_islanding(s,c)
    assert r["trip"][-1] and r["trip_cause"][-1]==1
    assert np.all(np.diff(r["trip"].astype(int))>=0)

def test_invalid_signal_shapes_and_settings_rejected():
    with pytest.raises(ValueError): replace(Config(),sample_period_s=0).validate()
    with pytest.raises(ValueError): detect_islanding({"time_s":np.zeros(2),"frequency_hz":np.zeros(3),"voltage_pu":np.zeros(2),"frequency_dither_hz":np.zeros(2),"reactive_dither_pu":np.zeros(2)})
