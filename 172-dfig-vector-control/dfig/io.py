from __future__ import annotations
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

def write_outputs(out, wind, result, reactive_ref_var):
    out.mkdir(parents=True,exist_ok=True)
    keys=("p_export_w","q_export_var","p_ref_w","q_ref_var","speed_rad_s","turbine_power_w",
          "torque_nm","flux_wb","flux_q_wb","ir_d_a","ir_q_a","ir_d_ref_a","ir_q_ref_a","vr_mag_v","voltage_limited","current_limited")
    with (out/"dfig_profile.csv").open("w",newline="") as f:
        w=csv.writer(f); w.writerow(["time_s","wind_m_s",*keys])
        for i,t in enumerate(result["time_s"]): w.writerow([t,wind[i],*[result[k][i] for k in keys]])
    tail=slice(max(0,len(wind)-max(1,len(wind)//5)),len(wind))
    p_err=float(np.mean(np.abs(result["p_export_w"][tail]-result["p_ref_w"][tail])))
    q_err=float(np.mean(np.abs(result["q_export_var"][tail]-result["q_ref_var"][tail])))
    summary={"model":"averaged_dq_dfig_stator_flux_oriented_control",
      "claim_boundary":"Synthetic reduced-order averaged converter model; not a validated turbine or grid-code design.",
      "samples":len(wind),"duration_s":float(result["time_s"][-1]),"mean_wind_m_s":float(np.mean(wind)),
      "active_power_reference_mean_w":float(np.mean(result["p_ref_w"][tail])),
      "active_power_export_mean_w":float(np.mean(result["p_export_w"][tail])),
      "active_power_mean_abs_error_w":p_err,"reactive_power_reference_var":reactive_ref_var,
      "reactive_power_mean_export_var":float(np.mean(result["q_export_var"][tail])),"reactive_power_mean_abs_error_var":q_err,
      "maximum_rotor_current_a":float(np.max(np.hypot(result["ir_d_a"],result["ir_q_a"]))),
      "maximum_rotor_voltage_v":float(np.max(result["vr_mag_v"])),
      "rotor_voltage_limited_fraction":float(np.mean(result["voltage_limited"])),
      "rotor_current_limited_fraction":float(np.mean(result["current_limited"]))}
    (out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    t=result["time_s"]
    fig,ax=plt.subplots(3,1,figsize=(10,8),sharex=True)
    ax[0].plot(t,result["p_export_w"]/1e6,label="P export"); ax[0].plot(t,result["p_ref_w"]/1e6,"--",label="P ref")
    ax[0].plot(t,result["q_export_var"]/1e6,label="Q export"); ax[0].plot(t,result["q_ref_var"]/1e6,"--",label="Q ref")
    ax[0].set_ylabel("Power (MW/Mvar)"); ax[0].legend(ncol=4,fontsize=8); ax[0].grid(True,alpha=.25)
    ax[1].plot(t,result["speed_rad_s"]); ax[1].set_ylabel("Rotor speed (rad/s)"); ax[1].grid(True,alpha=.25)
    ax[2].plot(t,result["flux_wb"],label="|stator flux|"); ax[2].plot(t,result["vr_mag_v"],label="rotor voltage (V)")
    ax[2].set(xlabel="Time (s)",ylabel="Flux (Wb) / voltage (V)"); ax[2].legend(); ax[2].grid(True,alpha=.25)
    fig.suptitle("DFIG stator-flux-oriented control (synthetic)"); fig.tight_layout(); fig.savefig(out/"dfig_control.svg"); plt.close(fig)
    return summary
