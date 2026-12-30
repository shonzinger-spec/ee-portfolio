import csv,json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from .model import CAUSES,Config,detect_islanding,simulate_case

def write_outputs(config,duration_s,out,noise_seed=176,separation_s=1.5):
    out.mkdir(parents=True,exist_ok=True)
    cases={};signals={}
    for name,island,seed in (("island",True,noise_seed),("grid_connected",False,noise_seed+1)):
        s=simulate_case(island,duration_s,config,seed,separation_s=separation_s);d=detect_islanding(s,config);signals[name]=(s,d)
        cases[name]={"trip":bool(d["trip"][-1]),"trip_cause":CAUSES[int(d["trip_cause"][-1])],"trip_time_s":d["trip_time_s"],
                     "separation_time_s":separation_s if island else None,
                     "trip_delay_after_separation_s":round(d["trip_time_s"]-separation_s,6) if island and d["trip_time_s"] is not None else None,
                     "max_frequency_deviation_hz":float(np.max(np.abs(s["frequency_hz"]-config.nominal_frequency_hz))),
                     "min_voltage_pu":float(np.min(s["voltage_pu"])),"max_voltage_pu":float(np.max(s["voltage_pu"])),
                     "max_dither_response_ratio":float(np.max(d["response_ratio"]))}
    s,d=signals["island"]
    with (out/"island_relay_trace.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["time_s","true_island","frequency_hz","voltage_pu","frequency_dither_hz","reactive_dither_pu","response_ratio","response_coherence","trip","cause"])
        for i,t in enumerate(s["time_s"]):w.writerow([t,s["true_island"][i],s["frequency_hz"][i],s["voltage_pu"][i],s["frequency_dither_hz"][i],s["reactive_dither_pu"][i],d["response_ratio"][i],d["response_coherence"][i],d["trip"][i],CAUSES[int(d["trip_cause"][i])]])
    summary={"model":"synthetic_active_frequency_and_reactive_dither_islanding_relay",
      "claim_boundary":"Reduced-order algorithm demonstration; not certified protection, relay settings, or IEEE 1547.1 testing.",
      "duration_s":duration_s,"sample_period_s":config.sample_period_s,"passive_frequency_limit_hz":config.passive_frequency_limit_hz,
      "response_ratio_trip_threshold":config.response_ratio_trip,"response_coherence_trip_threshold":config.response_coherence_trip,"results":cases}
    (out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    fig,ax=plt.subplots(3,1,figsize=(10,8),sharex=True)
    for name,(sig,det) in signals.items():
        ax[0].plot(sig["time_s"],sig["frequency_hz"],label=name)
        ax[1].plot(sig["time_s"],det["response_ratio"],label=name)
    ax[0].axvline(separation_s,color="k",ls=":",label="separation")
    ax[0].axhline(config.nominal_frequency_hz,color="k",ls="--");ax[0].set_ylabel("Frequency (Hz)");ax[0].legend();ax[0].grid(True,alpha=.25)
    ax[1].axhline(config.response_ratio_trip,color="r",ls="--");ax[1].set_ylabel("Dither response ratio");ax[1].legend();ax[1].grid(True,alpha=.25)
    ax[2].plot(s["time_s"],s["frequency_dither_hz"],label="frequency shift (Hz)")
    ax[2].plot(s["time_s"],s["reactive_dither_pu"],label="reactive dither (pu)")
    ax[2].set(xlabel="Time (s)",ylabel="Injected dither");ax[2].legend();ax[2].grid(True,alpha=.25)
    fig.suptitle("Active islanding detection (synthetic matched-load case)");fig.tight_layout();fig.savefig(out/"relay_response.svg");plt.close(fig)
    return summary
