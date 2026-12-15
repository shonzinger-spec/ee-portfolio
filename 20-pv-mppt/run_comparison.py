"""Run both MPPT strategies through identical moving-cloud profiles."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from pv_mppt import PVConfig, power_curve, simulate_controller, string_voltage

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
po = simulate_controller("po")
inccond = simulate_controller("inccond")
time = po["time_s"]
profiles = np.array([po["irradiance_w_m2"][i] for i in range(len(time))])

np.savetxt(DOCS / "comparison.csv", np.column_stack([
    time, profiles, po["voltage_pv_v"], po["power_pv_w"], po["voltage_out_v"],
    po["duty"], inccond["voltage_pv_v"], inccond["power_pv_w"],
    inccond["voltage_out_v"], inccond["duty"],
]), delimiter=",", comments="", header=(
    "time_s,irradiance_substring_1,irradiance_substring_2,irradiance_substring_3,"
    "po_pv_voltage_v,po_pv_power_w,po_output_voltage_v,po_duty,"
    "inccond_pv_voltage_v,inccond_pv_power_w,inccond_output_voltage_v,inccond_duty"))

fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
axes[0].plot(time, po["power_pv_w"], label="P&O")
axes[0].plot(time, inccond["power_pv_w"], label="Incremental conductance")
axes[0].set_ylabel("PV power (W)"); axes[0].legend()
axes[1].plot(time, po["voltage_pv_v"], label="P&O")
axes[1].plot(time, inccond["voltage_pv_v"], label="Incremental conductance")
axes[1].plot(time, po["reference_voltage_v"], linestyle="--", alpha=.6, label="P&O reference")
axes[1].set_ylabel("PV voltage (V)"); axes[1].legend()
axes[2].plot(time, po["voltage_out_v"], label="P&O")
axes[2].plot(time, inccond["voltage_out_v"], label="Incremental conductance")
axes[2].set_ylabel("Converter output (V)"); axes[2].set_xlabel("Time (s)"); axes[2].legend()
fig.suptitle("Averaged buck-boost converter under partial shading")
fig.tight_layout()
fig.savefig(DOCS / "comparison.png", dpi=160)

config = PVConfig()
voltage_grid = np.linspace(0, string_voltage(0, profiles[-1], config), 300)
_, final_mpp = power_curve(profiles[-1], voltage_grid, config)
print("metric,value,unit")
print(f"duration_s,{time[-1]:.3f},s")
print(f"po_mean_power_w,{np.mean(po['power_pv_w']):.4f},W")
print(f"inccond_mean_power_w,{np.mean(inccond['power_pv_w']):.4f},W")
print(f"po_final_power_w,{po['power_pv_w'][-1]:.4f},W")
print(f"inccond_final_power_w,{inccond['power_pv_w'][-1]:.4f},W")
print(f"final_irradiance_mpp_w,{np.max(final_mpp):.4f},W")
print(f"po_final_output_v,{po['voltage_out_v'][-1]:.4f},V")
print(f"inccond_final_output_v,{inccond['voltage_out_v'][-1]:.4f},V")
