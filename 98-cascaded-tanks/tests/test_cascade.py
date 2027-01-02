import csv
import json
import math
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from tankcascade.io import load_config,robustness,run
from tankcascade.model import (PID,CascadeConfig,PIDConfig,Scenario,inlet_flow,intertank_flow,simulate,steady_state)

CFG=CascadeConfig(dt_s=0.02)
HOLD=Scenario("hold",300,0.65,0.40,((0,0.5),),((0,2.0),))


def test_flows_by_hand():
    assert inlet_flow(0.5,0.5,2.0,0.0003)==pytest.approx(0.0003*0.5*math.sqrt(1.5/2.0))
    assert inlet_flow(2.0,0.5,2.0,0.0003)==inlet_flow(1.0,0.5,2.0,0.0003)
    assert inlet_flow(1.0,1.5,1.2,0.0003)==0
    assert intertank_flow(0.45,0.2,2e-4)==pytest.approx(1e-4)
    assert intertank_flow(0.2,0.45,2e-4)==pytest.approx(-1e-4)
    assert intertank_flow(0.2,0.2,2e-4)==0


def test_tanks_and_valve_match_an_ordinary_equation_solver():
    # A fixed valve command: controllers that always ask for 0.6.
    fixed=replace(CFG,flow_pid=PIDConfig(0,0,output_bias=0.6),valve_time_constant_s=2.0)
    scenario=Scenario("open",120,0.3,0.9,((0,0.5),),((0,2.0),))
    r=simulate(fixed,scenario)
    def rhs(_,s):
        a,b,u=s
        q=3e-4*u*math.sqrt((2-a)/2);c=2e-4*math.copysign(math.sqrt(abs(a-b)),a-b);o=1e-4*math.sqrt(b)
        return [(q-c)/0.02,(c-o)/0.025,(0.6-u)/2.0]
    reference=solve_ivp(rhs,(0,120),[0.3,0.9,0.2],t_eval=[10,40,120],rtol=1e-9,atol=1e-12).y
    at=[round(t/0.02) for t in (10,40,120)]
    assert r["level1_m"][at]==pytest.approx(reference[0],abs=2e-5)
    assert r["level2_m"][at]==pytest.approx(reference[1],abs=2e-5)
    assert r["valve_opening"][at]==pytest.approx(reference[2],abs=1e-6)


def test_answer_does_not_depend_on_the_time_step():
    a,b=(simulate(replace(CFG,dt_s=dt),Scenario("s")) for dt in (0.02,0.005))
    assert a["level2_m"][::50]==pytest.approx(b["level2_m"][::200],abs=5e-5)


def test_controller_by_hand():
    pid=PID(PIDConfig(kp=2,ki=0.5,kd=3,output_min=-100,output_max=100,derivative_tau_s=0))
    assert pid.update(1.0,0.0,0.1)==pytest.approx(2+0.05)
    assert pid.update(1.0,0.2,0.1)==pytest.approx(1.6+0.05+0.04-3*0.2/0.1)
    filtered=PID(PIDConfig(kp=0,ki=0,kd=1,output_min=-100,output_max=100,derivative_tau_s=0.3))
    filtered.update(0,0,0.1)
    assert filtered.update(0,0.1,0.1)==pytest.approx(-1*0.25)


def test_controller_does_not_wind_up():
    pid=PID(PIDConfig(kp=1,ki=1,output_min=0,output_max=1))
    for _ in range(1000):pid.update(5,0,0.1)
    assert pid.update(0,0.1,0.1)==0
    banded=PID(PIDConfig(kp=0,ki=1,output_min=-9,output_max=9,integral_band=0.5))
    for _ in range(10):assert banded.update(1,0,0.1)==0
    assert banded.update(0.4,0,0.1)==pytest.approx(0.04)


def test_slow_loop_runs_once_per_period():
    r=simulate(replace(CFG,outer_period_s=0.5,level_noise_m=0.001),replace(HOLD,duration_s=200))
    changes=np.nonzero(np.diff(r["flow_setpoint_m3_s"]))[0]+1
    assert np.all(changes%25==0)
    assert len(changes)>250


def test_level_reaches_each_target_and_survives_the_supply_drop():
    scenario=Scenario("track");r=simulate(CFG,scenario)
    error=1000*(r["level2_m"]-r["level_setpoint_m"]);t=r["time_s"]
    assert abs(error[(t>80)&(t<120)]).max()<4
    assert abs(error[t>200]).max()<7
    assert abs(error[t>=210]).max()<4
    assert error[t<120].max()<5
    flow=abs(r["flow_setpoint_m3_s"]-r["inlet_flow_m3_s"])
    assert flow[(t>=211)&(t<215)].max()<3e-6
    assert np.all((r["valve_opening"]>=0)&(r["valve_opening"]<=1))


def test_control_survives_a_plant_it_does_not_know():
    rows={r["case"]:r for r in robustness(CFG,Scenario("track"))}
    for row in rows.values():
        assert row["largest_error_80s_after_last_target_m"]<0.010
        assert row["final_error_m"]<0.006
    exact=rows["controller knows the outlet exactly"]
    wrong=rows["outlet really 17% smaller than the controller thinks"]
    assert wrong["largest_error_after_supply_change_m"]>1.5*exact["largest_error_after_supply_change_m"]
    long=simulate(replace(CFG,outlet_estimate_factor=1.2),replace(HOLD,duration_s=900))
    assert abs(long["final_level_error_m"])<0.0005


def test_noise_has_the_stated_level_and_repeats():
    quiet,noisy,again=(simulate(replace(CFG,level_noise_m=n,outer_period_s=0.02,level_pid=PIDConfig(1e-4,0,output_max=1)),replace(HOLD,duration_s=60))
                       for n in (0,0.01,0.01))
    assert np.array_equal(noisy["flow_setpoint_m3_s"],again["flow_setpoint_m3_s"])
    expected=1e-4*(0.5-noisy["level2_m"])+1e-4*math.sqrt(0.5)
    assert np.std(noisy["flow_setpoint_m3_s"]-expected)==pytest.approx(1e-6,rel=0.05)
    assert np.std(quiet["flow_setpoint_m3_s"]-1e-4*(0.5-quiet["level2_m"]))<1e-12


def test_steady_state_by_hand():
    s=steady_state(CFG,0.64,2.0)
    assert s.flow_m3_s==pytest.approx(0.8e-4)
    assert s.level1_m==pytest.approx(0.64+0.16)
    assert s.valve_opening==pytest.approx(0.8/3/math.sqrt(0.6))
    assert s.reachable
    assert not steady_state(CFG,0.5,0.4).reachable
    assert not steady_state(CFG,1.7,20.0).reachable
    r=simulate(CFG,replace(HOLD,duration_s=900))
    assert r["level1_m"][-1]==pytest.approx(steady_state(CFG,0.5,2.0).level1_m,abs=0.002)
    assert r["valve_opening"][-1]==pytest.approx(steady_state(CFG,0.5,2.0).valve_opening,abs=0.002)


def test_water_is_accounted_for_even_when_a_tank_overflows():
    full=Scenario("full",120,1.79,1.0,((0,1.75),),((0,6.0),))
    for scenario in (Scenario("track"),full):
        r=simulate(CFG,scenario)
        assert abs(r["mass_balance_integral_m3"])<2e-6
    assert r["spilled_m3"][-1]>0.005
    assert np.all(np.diff(r["spilled_m3"])>=0)
    second=Scenario("second",20,1.8,1.795,((0,1.8),),((0,6.0),))
    r=simulate(replace(CFG,outlet_coefficient_m25_s=1e-6),second)
    assert r["level2_m"].max()<=1.8
    assert abs(r["mass_balance_integral_m3"])<2e-6


@pytest.mark.parametrize("change",[{"dt_s":0.3},{"dt_s":0.03},{"outer_period_s":math.nan},{"tank1_area_m2":0},{"level_noise_m":-1},
                                   {"level_noise_m":math.nan},{"outlet_estimate_factor":0},{"valve_time_constant_s":0.01},
                                   {"flow_pid":PIDConfig(math.nan,0)},{"flow_pid":PIDConfig(-1,0)},{"flow_pid":PIDConfig(1,0,integral_band=0)}])
def test_bad_plants_are_refused(change):
    CFG.validate()
    with pytest.raises(ValueError):replace(CFG,**change).validate()


@pytest.mark.parametrize("name",["tank1_area_m2","tank2_area_m2","intertank_coefficient_m25_s","outlet_coefficient_m25_s","inlet_max_flow_m3_s",
                                  "supply_head_m","valve_time_constant_s","max_level_m","dt_s","outer_period_s","outlet_estimate_factor"])
def test_missing_plant_values_are_refused(name):
    with pytest.raises(ValueError,match="finite and positive"):replace(CFG,**{name:math.nan}).validate()


@pytest.mark.parametrize("change",[{"setpoint_schedule":((0,.5),(0,.6))},{"setpoint_schedule":((1,.5),)},{"setpoint_schedule":((0,2.0),)},
                                   {"supply_head_schedule":((0,0),)},{"supply_head_schedule":((0,math.nan),)},
                                   {"initial_level1_m":1.9},{"initial_level2_m":math.nan},{"duration_s":0},{"name":""}])
def test_bad_scenarios_are_refused(change):
    HOLD.validate(CFG)
    with pytest.raises(ValueError):replace(HOLD,**change).validate(CFG)


def test_files_and_warnings(tmp_path):
    path=tmp_path/"config.json"
    path.write_text(json.dumps({"plant":{"dt_s":0.02},"scenarios":[
        {"name":"low","duration_s":30,"setpoint_schedule":[[0,0.5]],"supply_head_schedule":[[0,0.4]]},
        {"name":"over","duration_s":60,"initial_level1_m":1.79,"initial_level2_m":1.0,"setpoint_schedule":[[0,1.0]],"supply_head_schedule":[[0,6]]},
        {"name":"fine","duration_s":30,"setpoint_schedule":[[0,0.5],[25,0.55]],"supply_head_schedule":[[0,2.0]]}]}))
    done=subprocess.run([sys.executable,"-m","tankcascade","--input",str(path),"--output",str(tmp_path/"out")],check=True,capture_output=True,text=True)
    assert "low: a level of 0.5 m cannot be held with a supply head of 0.4 m" in done.stdout
    assert "fine:" not in done.stdout
    with (tmp_path/"out"/"fine"/"trajectory.csv").open() as f:rows=list(csv.reader(f))
    assert len(rows)==1502 and len(rows[0])==11
    assert (tmp_path/"out"/"fine"/"response.png").read_bytes().startswith(b"\x89PNG")
    path.write_text('{"scenarios": [{"nme": 1}]}')
    bad=subprocess.run([sys.executable,"-m","tankcascade","--input",str(path)],capture_output=True,text=True)
    assert bad.returncode==2 and "Traceback" not in bad.stderr
    config,scenarios=CFG,[Scenario("spill",120,1.79,1.0,((0,1.75),),((0,6.0),))]
    report=run(config,scenarios,tmp_path/"two")["scenarios"][0]
    assert any("litres lost" in w for w in report["warnings"])


def test_example_file_matches_the_built_in_settings():
    from pathlib import Path
    config,scenarios=load_config(Path(__file__).resolve().parents[1]/"examples"/"cascade.json")
    assert config==CascadeConfig()
    assert scenarios[0].duration_s==300
