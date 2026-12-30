"""Run both MPPT strategies through identical moving-cloud profiles."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from pv_mppt import highest_peak_power, simulate_controller

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
TRACKERS = (("po", "P&O", "tab:blue"), ("inccond", "Incremental conductance", "tab:orange"),
            ("scan", "P&O with peak scan", "tab:green"))
runs = {name: simulate_controller(name) for name, _, _ in TRACKERS}
po = runs["po"]
time = po["time_s"]
profiles = po["irradiance_w_m2"]

np.savetxt(DOCS / "comparison.csv", np.column_stack(
    [time, profiles] + [runs[name][key] for name, _, _ in TRACKERS
                        for key in ("voltage_pv_v", "power_pv_w", "voltage_out_v", "duty")]),
    delimiter=",", comments="", header=",".join(
        ["time_s", "irradiance_substring_1", "irradiance_substring_2", "irradiance_substring_3"]
        + [f"{name}_{key}" for name, _, _ in TRACKERS
           for key in ("pv_voltage_v", "pv_power_w", "output_voltage_v", "duty")]))

# Split the run where the cloud pattern changes and find the highest point of each curve.
edges = np.flatnonzero(np.any(np.diff(profiles, axis=0) != 0, axis=1)) + 1
segments = [(first, last, highest_peak_power(profiles[first]))
            for first, last in zip(np.r_[0, edges], np.r_[edges, len(time)])]
available = np.concatenate([np.full(last - first, best) for first, last, best in segments])

fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
for name, label, color in TRACKERS:
    style = dict(color=color, linestyle="--" if name == "inccond" else "-", label=label)
    axes[0].plot(time, runs[name]["power_pv_w"], **style)
    axes[1].plot(time, runs[name]["voltage_pv_v"], **style)
    axes[2].plot(time, runs[name]["voltage_out_v"], **style)
axes[0].step(time, available, where="post", color="black", linestyle=":", label="Highest peak available")
axes[0].set_ylabel("PV power (W)"); axes[0].legend(ncol=2)
axes[1].set_ylabel("PV voltage (V)")
axes[2].set_ylabel("Converter output (V)"); axes[2].set_xlabel("Time (s)")
fig.suptitle("Averaged buck-boost converter under partial shading")
fig.tight_layout()
fig.savefig(DOCS / "comparison.png", dpi=160)

print("metric,value,unit")
print(f"duration_s,{time[-1]:.3f},s")
print(f"available_mean_power_w,{np.mean(available):.4f},W")
for name, _, _ in TRACKERS:
    print(f"{name}_mean_power_w,{np.mean(runs[name]['power_pv_w']):.4f},W")
one_second = int(round(1.0 / (time[1] - time[0])))
for number, (first, last, best) in enumerate(segments, 1):
    print(f"pattern_{number}_highest_peak_w,{best:.4f},W")
    for name, _, _ in TRACKERS:
        settled = np.mean(runs[name]["power_pv_w"][last - one_second:last])
        print(f"pattern_{number}_{name}_last_second_percent_of_peak,{100 * settled / best:.1f},%")
