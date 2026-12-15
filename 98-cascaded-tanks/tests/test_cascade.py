import csv
import json

import numpy as np
import pytest

from tankcascade.io import load_config,run
from tankcascade.model import (CascadeConfig,PIDConfig,Scenario,inlet_flow,
                               intertank_flow,simulate)


def test_non_linear_valve_and_signed_intertank_flow():
    assert inlet_flow(0.5,0.5,2.0,0.0003)==pytest.approx(
        0.0003*0.5*np.sqrt((2.0-0.5)/2.0))
    assert inlet_flow(2.0,0.5,2.0,0.0003)<=0.0003
    assert intertank_flow(0.8,0.2,2e-4)==pytest.approx(-intertank_flow(0.2,0.8,2e-4))
    assert intertank_flow(0.2,0.2,2e-4)==0


def test_nested_controllers_track_scheduled_level_and_bound_all_states():
    config=CascadeConfig()
    scenario=Scenario("track",duration_s=180)
    result=simulate(config,scenario)
    assert abs(result["final_level_error_m"])<0.003
    assert result["level2_m"].max()<0.59
    assert result["level1_m"].max()<1.0
    assert np.all((result["valve_opening"]>=0)&(result["valve_opening"]<=1))
    assert result["flow_setpoint_m3_s"].min()>=0
    assert result["flow_setpoint_m3_s"].max()<=config.level_pid.output_max
    assert abs(result["mass_balance_integral_m3"])<1e-5


def test_fast_inner_flow_loop_recovers_after_supply_head_disturbance():
    result=simulate(CascadeConfig(),Scenario("disturbance",duration_s=60))
    assert CascadeConfig().outer_period_s/CascadeConfig().dt_s==pytest.approx(20)
    error=np.abs(result["flow_setpoint_m3_s"]-result["inlet_flow_m3_s"])
    after=(result["time_s"]>=46)&(result["time_s"]<=50)
    assert np.max(error[after])<3e-6


def test_fixed_setpoint_disturbance_returns_toward_target():
    scenario=Scenario("fixed",duration_s=180,setpoint_schedule=((0.0,0.5),),
                      supply_head_schedule=((0.0,2.0),(45.0,1.55)))
    result=simulate(CascadeConfig(),scenario)
    assert abs(result["final_level_error_m"])<0.015


def test_controller_and_plant_inputs_validate():
    with pytest.raises(ValueError):
        CascadeConfig(dt_s=0.3,outer_period_s=0.2).validate()
    with pytest.raises(ValueError):
        Scenario("bad",setpoint_schedule=((0.0,0.5),(0.0,0.6))).validate(CascadeConfig())
    with pytest.raises(ValueError):
        PIDConfig(kp=float("nan"),ki=0).validate()


def test_cli_emits_parseable_csv_summary_and_plot(tmp_path):
    config_path=tmp_path/"config.json"
    config_path.write_text(json.dumps({"plant":{"dt_s":0.02,"outer_period_s":0.1},
      "scenarios":[{"name":"short","duration_s":1.0,"initial_level1_m":0.65,
        "initial_level2_m":0.4,"setpoint_schedule":[[0,0.5]],
        "supply_head_schedule":[[0,2.0]]}]}))
    config,scenarios=load_config(config_path)
    summary=run(config,scenarios,tmp_path/"out")
    report=summary["scenarios"][0]
    folder=tmp_path/"out"/"short"
    with (folder/"trajectory.csv").open() as f: rows=list(csv.reader(f))
    assert len(rows)==report["sample_count"]+1
    assert len(rows[0])==11
    assert json.loads((tmp_path/"out"/"summary.json").read_text())["scenarios"][0]["scenario"]=="short"
    assert (folder/"response.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
