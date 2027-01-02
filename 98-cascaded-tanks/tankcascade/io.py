from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import CascadeConfig,PIDConfig,Scenario,simulate,steady_state


CASES=(("controller knows the outlet exactly",{}),
       ("outlet really 25% larger than the controller thinks",{"outlet_estimate_factor":0.8}),
       ("outlet really 17% smaller than the controller thinks",{"outlet_estimate_factor":1.2}),
       ("pipe between the tanks 30% narrower",{"intertank_coefficient_m25_s":0.7}),
       ("valve four times slower",{"valve_time_constant_s":4.0}),
       ("level sensor noise of 1 mm",{"level_noise_m":0.001}))


def level_errors(result:dict,scenario:Scenario)->dict[str,float|None]:
    """How far the second tank is from its target once it has had time to get there."""
    time=result["time_s"];error=abs(result["level_setpoint_m"]-result["level2_m"])
    changes=[t for t,_ in scenario.setpoint_schedule]
    settled=(time>=changes[-1]+80)
    drops=[t for t,_ in scenario.supply_head_schedule if t>0]
    after=(time>=drops[-1]) if drops else settled
    worst=lambda part:float(error[part].max()) if part.any() else None
    return {"largest_error_80s_after_last_target_m":worst(settled),
            "largest_error_after_supply_change_m":worst(after),
            "final_error_m":float(error[-1])}


def robustness(config:CascadeConfig,scenario:Scenario)->list[dict]:
    """The same scenario when the plant is not what the controller was tuned for."""
    rows=[]
    for name,change in CASES:
        values={k:v*getattr(config,k) if k in ("intertank_coefficient_m25_s","valve_time_constant_s") else v
                for k,v in change.items()}
        result=simulate(replace(config,**values),scenario)
        rows.append({"case":name,**level_errors(result,scenario)})
    return rows


def warnings_for(config:CascadeConfig,scenario:Scenario,result:dict)->list[str]:
    found=[]
    for start,level in scenario.setpoint_schedule:
        for time,head in scenario.supply_head_schedule:
            following=[t for t,_ in scenario.setpoint_schedule if t>start]
            later=[t for t,_ in scenario.supply_head_schedule if t>time]
            if max(start,time)>=min([scenario.duration_s]+following) or max(start,time)>=min([scenario.duration_s]+later):
                continue  # these two are never active together
            if not steady_state(config,level,head).reachable:
                found.append(f"a level of {level:g} m cannot be held with a supply head of {head:g} m")
    spilled=float(result["spilled_m3"][-1])
    if spilled>0:found.append(f"a tank overflowed: {1000*spilled:.2f} litres lost")
    return found


def load_config(path:Path)->tuple[CascadeConfig,list[Scenario]]:
    data=json.loads(path.read_text())
    raw=dict(data.get("plant",{}))
    if "flow_pid" in raw: raw["flow_pid"]=PIDConfig(**raw["flow_pid"])
    if "level_pid" in raw: raw["level_pid"]=PIDConfig(**raw["level_pid"])
    config=CascadeConfig(**raw)
    scenarios=[]
    for raw_scenario in data["scenarios"]:
        item=dict(raw_scenario)
        for field in ("setpoint_schedule","supply_head_schedule"):
            if field in item:item[field]=tuple(tuple(pair) for pair in item[field])
        scenarios.append(Scenario(**item))
    if len({s.name for s in scenarios})!=len(scenarios):
        raise ValueError("scenario names must be unique")
    return config,scenarios


def run(config:CascadeConfig,scenarios:list[Scenario],output:Path)->dict:
    output.mkdir(parents=True,exist_ok=True); reports=[]
    for scenario in scenarios:
        result=simulate(config,scenario); folder=output/scenario.name; folder.mkdir(parents=True,exist_ok=True)
        keys=("time_s","level1_m","level2_m","level_setpoint_m","flow_setpoint_m3_s",
              "inlet_flow_m3_s","intertank_flow_m3_s","outlet_flow_m3_s","valve_opening",
              "valve_command","supply_head_m")
        with (folder/"trajectory.csv").open("w",newline="") as f:
            writer=csv.writer(f);writer.writerow(keys)
            for i in range(len(result["time_s"])):
                writer.writerow([f"{float(result[k][i]):.12g}" for k in keys])
        time=result["time_s"]
        flow_error=result["flow_setpoint_m3_s"]-result["inlet_flow_m3_s"]
        report={"scenario":scenario.name,"sample_count":len(time),
          "level_setpoint_final_m":float(result["level_setpoint_m"][-1]),
          "level2_final_m":float(result["level2_m"][-1]),
          "final_level_error_m":float(result["final_level_error_m"]),
          "level2_max_m":float(result["level2_m"].max()),
          "level1_max_m":float(result["level1_m"].max()),
          "flow_rmse_m3_s":float((sum(flow_error**2)/len(flow_error))**0.5),
          "valve_min":float(result["valve_opening"].min()),"valve_max":float(result["valve_opening"].max()),
          **level_errors(result,scenario),"spilled_m3":float(result["spilled_m3"][-1]),
          "warnings":warnings_for(config,scenario,result),
          "mass_balance_integral_m3":float(result["mass_balance_integral_m3"]),
          "outer_period_s":config.outer_period_s,"inner_period_s":config.dt_s,
          "inner_updates_per_outer_nominal":round(config.outer_period_s/config.dt_s)}
        reports.append(report)
        fig,axes=plt.subplots(3,1,figsize=(11,9),sharex=True)
        axes[0].plot(time,result["level1_m"],label="tank 1 level")
        axes[0].plot(time,result["level2_m"],label="tank 2 level")
        axes[0].plot(time,result["level_setpoint_m"],"--",label="tank 2 level setpoint")
        axes[0].set_ylabel("Level (m)");axes[0].legend();axes[0].grid(alpha=.25)
        axes[1].plot(time,result["inlet_flow_m3_s"]*1e6,label="measured inlet flow")
        axes[1].plot(time,result["flow_setpoint_m3_s"]*1e6,"--",label="inner flow setpoint")
        axes[1].set_ylabel("Flow (mL/s)");axes[1].legend();axes[1].grid(alpha=.25)
        axes[2].plot(time,result["valve_opening"],label="valve opening")
        axes[2].plot(time,result["valve_command"],"--",label="valve command",alpha=.7)
        axes[2].set(xlabel="Time (s)",ylabel="Opening (0–1)");axes[2].legend();axes[2].grid(alpha=.25)
        fig.suptitle(f"{scenario.name}: cascaded level/flow simulation")
        fig.tight_layout();fig.savefig(folder/"response.png",dpi=150);plt.close(fig)
    rows=robustness(config,scenarios[0])
    with (output/"robustness.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(rows[0])
        for row in rows:writer.writerow([f"{v:.5f}" if isinstance(v,float) else v for v in row.values()])
    summary={"model":"two finite-area tanks coupled by signed gravity-head flow; cascaded outer level PID and inner nonlinear-valve flow PI",
      "sample_period_s":config.dt_s,"outer_period_s":config.outer_period_s,
      "integrator":"fixed-step RK4 for tank levels and first-order valve actuator",
      "scenarios":reports,"robustness_of_first_scenario":rows,
      "limitations":["synthetic plant parameters and controller tuning; not an identified industrial process",
        "no density/temperature variation, pipe inertance, cavitation, pump curve, actuator stiction, or hardware constraints",
        "demonstration only; no plant has been connected or controlled"]}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary
