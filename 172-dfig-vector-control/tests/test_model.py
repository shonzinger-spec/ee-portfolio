from dataclasses import replace
import numpy as np
import pytest
from dfig.model import Config, currents_from_flux, simulate, turbine_power

def test_flux_inductance_matrix_inverse():
    c=Config(); ids=np.array([120.0,-30.0]); idr=np.array([-45.0,80.0])
    ps=c.ls_h*ids+c.lm_h*idr; pr=c.lm_h*ids+c.lr_h*idr
    got_s,got_r=currents_from_flux(ps,pr,c)
    assert got_s==pytest.approx(ids); assert got_r==pytest.approx(idr)

def test_turbine_power_zero_and_rated_cap():
    c=Config(); ws=2*np.pi*c.frequency_hz
    assert turbine_power(0,ws/c.pole_pairs,c)==0
    assert turbine_power(40,ws/c.pole_pairs,c)<=c.rated_mech_power_w

def test_dfig_tracks_active_and_reactive_references_independently():
    c=replace(Config(),reactive_ref_var=150_000.0)
    r=simulate(np.full(5000,10.0),c); tail=slice(-500,None)
    p=float(np.mean(r["p_export_w"][tail])); pref=float(np.mean(r["p_ref_w"][tail]))
    q=float(np.mean(r["q_export_var"][tail]))
    assert abs(p-pref)/pref < .02
    assert abs(q-c.reactive_ref_var) < 10_000
    assert np.max(np.abs(r["flux_q_wb"])) < 1e-9

def test_voltage_saturation_is_reported_and_states_stay_finite():
    c=replace(Config(),rotor_voltage_limit_v=1.0)
    r=simulate(np.full(500,10.0),c)
    assert np.mean(r["voltage_limited"])>0
    assert np.isfinite(r["p_export_w"]).all()
    assert np.max(r["vr_mag_v"])<=c.rotor_voltage_limit_v+1e-9

def test_invalid_wind_or_inductance_is_rejected():
    with pytest.raises(ValueError): replace(Config(),lm_h=.2).validate()
    with pytest.raises(ValueError): simulate(np.array([10.0,np.nan]))
