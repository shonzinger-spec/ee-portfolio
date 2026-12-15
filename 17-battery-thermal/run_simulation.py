"""Run reproducible nominal and elevated-temperature illustrative scenarios."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from battery_model import CellConfig, simulate

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
time_s = np.arange(0.0, 1801.0, 5.0)
current_a = np.full(time_s.shape, 3.0)
nominal = simulate(time_s, current_a, initial_soc=0.9, initial_temp_c=25.0)
# Elevated starting temperature is a deliberate abuse case, not a normal use case.
abuse_config = CellConfig(reaction_preexponential_s=100.0,
                          reaction_activation_j_mol=30000.0)
abuse = simulate(time_s, current_a, config=abuse_config,
                 initial_soc=0.9, initial_temp_c=100.0)

rows = max(len(nominal["time_s"]), len(abuse["time_s"]))
table = np.full((rows, 10), np.nan)
for offset, result in ((0, nominal), (5, abuse)):
    count = len(result["time_s"])
    table[:count, offset:offset + 5] = np.column_stack([
        result["time_s"], np.full(count, 3.0), result["soc"],
        result["temperature_c"], result["reaction_fraction"],
    ])
np.savetxt(DOCS / "scenario_results.csv", table, delimiter=",", header=(
    "nominal_time_s,nominal_current_a,nominal_soc,nominal_temperature_c,"
    "nominal_reaction_fraction,abuse_time_s,abuse_current_a,abuse_soc,"
    "abuse_temperature_c,abuse_reaction_fraction"), comments="")

fig, axes = plt.subplots(3, 1, figsize=(9, 8), sharex=True)
axes[0].plot(nominal["time_s"] / 60, nominal["soc"], label="nominal")
axes[0].plot(abuse["time_s"] / 60, abuse["soc"], label="elevated-temperature abuse")
axes[0].set_ylabel("SOC fraction"); axes[0].legend()
axes[1].plot(nominal["time_s"] / 60, nominal["temperature_c"], label="nominal")
axes[1].plot(abuse["time_s"] / 60, abuse["temperature_c"], label="abuse")
axes[1].axhline(CellConfig().max_temp_c, color="red", linestyle="--", label="model limit")
axes[1].set_ylabel("Temperature (°C)"); axes[1].legend()
axes[2].plot(abuse["time_s"] / 60, abuse["reaction_fraction"], color="darkorange")
axes[2].set_ylabel("Reaction fraction"); axes[2].set_xlabel("Time (minutes)")
fig.suptitle("Illustrative single-cell electrothermal scenarios")
fig.tight_layout()
fig.savefig(DOCS / "scenario_plot.png", dpi=160)

print("scenario,duration_s,start_temp_C,end_temp_C,max_temp_C,start_SOC,end_SOC,max_reaction_fraction,final_status")
for name, initial, result in (("nominal", 25.0, nominal), ("abuse", 100.0, abuse)):
    print(f"{name},{result['time_s'][-1]:.4f},{initial:.2f},{result['temperature_c'][-1]:.3f},"
          f"{np.max(result['temperature_c']):.3f},{result['soc'][0]:.5f},"
          f"{result['soc'][-1]:.5f},{np.max(result['reaction_fraction']):.8f},"
          f"{result['status'][-1]}")
