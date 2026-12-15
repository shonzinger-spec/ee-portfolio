import numpy as np
import pytest
from v2g.model import Config,Fleet,optimize_fleet,immediate_charge_baseline

def small_fleet(**kw):
    base=dict(capacity_kwh=np.array([50.,60.]),initial_soc=np.array([.3,.4]),target_soc=np.array([.75,.8]),
        arrival_hour=np.array([0,1]),departure_hour=np.array([8,8]),charge_limit_kw=np.array([7.,7.]),
        discharge_limit_kw=np.array([5.,5.]),health_budget_kwh=np.array([40.,45.]))
    base.update(kw);return Fleet(**base)

def test_per_vehicle_energy_health_and_plug_window_constraints():
    f=small_fleet();c=Config(import_limit_kw=100,export_limit_kw=100)
    r=optimize_fleet(np.array([.06,.05,.04,.03,.03,.04,.1,.12]),f,c)
    assert r["success"]
    for i in range(f.count):
        assert np.all(r["charge_kw"][i,:f.arrival_hour[i]]==0)
        assert np.all(r["charge_kw"][i,f.departure_hour[i]:]==0)
        assert np.all(r["discharge_kw"][i,:f.arrival_hour[i]]==0)
        assert np.all(r["discharge_kw"][i,f.departure_hour[i]:]==0)
        assert r["energy_kwh"][i,f.departure_hour[i]]>=f.target_soc[i]*f.capacity_kwh[i]-1e-6
        assert np.sum(r["charge_kw"][i]+r["discharge_kw"][i])<=f.health_budget_kwh[i]+1e-6

def test_objective_and_grid_caps_match_reported_dispatch():
    f=small_fleet();c=Config(import_limit_kw=7,export_limit_kw=4)
    p=np.array([.04,.03,.02,.02,.04,.06,.10,.08])
    r=optimize_fleet(p,f,c);assert r["success"]
    assert np.max(r["grid_import_kw"])<=c.import_limit_kw+1e-7
    assert np.max(r["grid_export_kw"])<=c.export_limit_kw+1e-7
    rev=np.sum((r["discharge_kw"]-r["charge_kw"])*p[None,:])*c.dt_hours
    assert r["market_revenue"]==pytest.approx(rev)
    assert r["solver_objective"]==pytest.approx(r["net_objective"])

def test_infeasible_departure_request_is_reported():
    f=small_fleet(target_soc=np.array([.9,.8]),arrival_hour=np.array([7,1]),departure_hour=np.array([8,8]))
    r=optimize_fleet(np.full(8,.05),f,Config(import_limit_kw=100))
    assert not r["success"] and r["charge_kw"] is None

def test_immediate_charge_baseline_serves_feasible_requests():
    f=small_fleet();c=Config(import_limit_kw=100)
    b=immediate_charge_baseline(np.full(8,.05),f,c)
    assert b["served"].all()
    assert b["throughput_kwh"]>0

def test_validation_rejects_bad_prices_or_soc():
    f=small_fleet()
    with pytest.raises(ValueError): optimize_fleet(np.array([.05,np.nan]),f)
    with pytest.raises(ValueError): optimize_fleet(np.full(8,.05),small_fleet(initial_soc=np.array([.05,.4])))
