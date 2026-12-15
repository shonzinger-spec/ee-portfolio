from __future__ import annotations
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .model import Config, Fleet, immediate_charge_baseline, optimize_fleet

def write_outputs(prices,fleet,config,out):
    out.mkdir(parents=True,exist_ok=True)
    opt=optimize_fleet(prices,fleet,config)
    base=immediate_charge_baseline(prices,fleet,config)
    if not opt["success"]: raise RuntimeError(f"fleet optimization infeasible: {opt['message']}")
    n,t=opt["charge_kw"].shape; dt=config.dt_hours
    with (out/"grid_dispatch.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["hour","price_per_kwh","import_kw","export_kw","net_revenue"])
        for k in range(t):
            w.writerow([k,prices[k],opt["grid_import_kw"][k],opt["grid_export_kw"][k],
                        prices[k]*(opt["grid_export_kw"][k]-opt["grid_import_kw"][k])*dt])
    with (out/"vehicle_outcomes.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["vehicle","arrival_hour","departure_hour","initial_soc","target_soc","departure_soc","charge_kwh","discharge_kwh","health_budget_kwh","health_budget_used_kwh","served"])
        for i in range(n):
            charge=float(np.sum(opt["charge_kw"][i])*dt);dis=float(np.sum(opt["discharge_kw"][i])*dt)
            w.writerow([i,fleet.arrival_hour[i],fleet.departure_hour[i],fleet.initial_soc[i],fleet.target_soc[i],
                        opt["energy_kwh"][i,int(fleet.departure_hour[i])]/fleet.capacity_kwh[i],charge,dis,
                        fleet.health_budget_kwh[i],charge+dis,True])
    revenue=opt["market_revenue"]; baseline_revenue=base["market_revenue"]
    summary={"model":"linear_day_ahead_v2g_fleet_scheduler","claim_boundary":"Synthetic positive-price LP; throughput degradation is a proxy, not cell-aging or financial advice.",
      "vehicles":n,"horizon_hours":t,"dt_hours":dt,"solver_status":opt["status"],
      "optimized_market_revenue_usd":revenue,"optimized_degradation_cost_proxy_usd":opt["degradation_cost"],
      "optimized_net_objective_usd":opt["net_objective"],"baseline_market_revenue_usd":baseline_revenue,
      "net_objective_improvement_vs_immediate_baseline_usd":opt["net_objective"]-(baseline_revenue-base["degradation_cost"]),
      "optimized_throughput_kwh":opt["throughput_kwh"],"baseline_throughput_kwh":base["throughput_kwh"],
      "baseline_departure_targets_served":int(np.sum(base["served"])),
      "optimized_departure_targets_served":n,
      "peak_grid_import_kw":float(np.max(opt["grid_import_kw"])),"peak_grid_export_kw":float(np.max(opt["grid_export_kw"])),
      "grid_import_limit_kw":config.import_limit_kw,"grid_export_limit_kw":config.export_limit_kw}
    (out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    fig,ax=plt.subplots(3,1,figsize=(10,8),sharex=True);hours=np.arange(t)
    ax[0].plot(hours,prices,marker="o");ax[0].set_ylabel("Price ($/kWh)");ax[0].grid(True,alpha=.25)
    ax[1].plot(hours,opt["grid_import_kw"],label="optimized import");ax[1].plot(hours,opt["grid_export_kw"],label="optimized export")
    ax[1].plot(hours,base["grid_import_kw"],"--",label="baseline import");ax[1].set_ylabel("Fleet power (kW)");ax[1].legend();ax[1].grid(True,alpha=.25)
    ax[2].plot(hours,np.mean(opt["energy_kwh"][:,:t]/fleet.capacity_kwh[:,None],axis=0)*100)
    ax[2].set(xlabel="Hour",ylabel="Mean fleet SOC (%)");ax[2].grid(True,alpha=.25)
    fig.suptitle("EV fleet day-ahead V2G schedule (synthetic)");fig.tight_layout();fig.savefig(out/"fleet_dispatch.svg");plt.close(fig)
    return summary
