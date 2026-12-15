"""Solve example daily dispatch and generate evidence artifacts."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from microgrid_ems import DispatchConfig, example_inputs, solve_dispatch

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
inputs = example_inputs()
result = solve_dispatch(inputs)
columns = np.column_stack([
    result["hour"], inputs.load_kw, inputs.solar_available_kw,
    result["solar_used_kw"], result["diesel_kw"], result["grid_kw"],
    result["charge_kw"], result["discharge_kw"], result["soc_kwh"][:-1],
    result["soc_kwh"][1:], result["unserved_kw"], inputs.grid_price_per_kwh,
])
np.savetxt(DOCS / "dispatch.csv", columns, delimiter=",", comments="", header=(
    "hour,load_kw,solar_available_kw,solar_used_kw,diesel_kw,grid_import_kw,"
    "battery_charge_kw,battery_discharge_kw,soc_start_kwh,soc_end_kwh,unserved_kw,grid_price_per_kwh"))

fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
hour = result["hour"]
axes[0].plot(hour, inputs.load_kw, color="black", linewidth=2, label="facility load")
axes[0].bar(hour, result["solar_used_kw"], label="solar used")
axes[0].bar(hour, result["diesel_kw"], bottom=result["solar_used_kw"], label="diesel")
axes[0].bar(hour, result["grid_kw"], bottom=result["solar_used_kw"] + result["diesel_kw"], label="grid import")
axes[0].bar(hour, result["discharge_kw"], bottom=result["solar_used_kw"] + result["diesel_kw"] + result["grid_kw"], label="battery discharge")
axes[0].set_ylabel("Power (kW)"); axes[0].legend(ncol=3, fontsize=8)
axes[1].step(np.arange(25), result["soc_kwh"], where="post", color="green")
axes[1].set_ylabel("Battery energy (kWh)")
axes[2].step(hour, inputs.grid_price_per_kwh, where="mid", color="purple")
axes[2].set_ylabel("Grid tariff ($/kWh)"); axes[2].set_xlabel("Hour")
fig.suptitle("Microgrid MILP energy management — illustrative day")
fig.tight_layout()
fig.savefig(DOCS / "dispatch_plot.png", dpi=160)

print("metric,value,unit")
print(f"horizon_hours,{len(result['hour'])},hours")
print(f"diesel_rating,{DispatchConfig().diesel_max_kw:.1f},kW")
print(f"objective_cost,{result['objective_cost']:.4f},USD_per_day")
print(f"grid_import,{np.sum(result['grid_kw']):.4f},kWh")
print(f"diesel_generation,{np.sum(result['diesel_kw']):.4f},kWh")
print(f"solar_available,{np.sum(inputs.solar_available_kw):.4f},kWh")
print(f"solar_curtailment,{np.sum(result['curtail_kw']):.4f},kWh")
print(f"battery_charge,{np.sum(result['charge_kw']):.4f},kWh")
print(f"battery_discharge,{np.sum(result['discharge_kw']):.4f},kWh")
print(f"unserved_energy,{np.sum(result['unserved_kw']):.8f},kWh")
print(f"final_soc,{result['soc_kwh'][-1]:.4f},kWh")
print(f"solver_status,{result['solver_message']},text")
