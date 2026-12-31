"""Locate a synthetic high-impedance fault from two terminal records."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fault_locator import LineConfig, locate_fault, simulate_fault

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
config = LineConfig()
record = simulate_fault(137.42, fault_resistance_ohm=12000.0, config=config, seed=2026)
estimate = locate_fault(record["current_a"], record["current_b"], config)
if not estimate["located"]:
    raise SystemExit("not located: " + estimate["reason"])
error_m = 1000.0 * (estimate["distance_km"] - record["true_distance_km"])
np.savetxt(DOCS / "terminal_waveforms.csv", np.column_stack([
    record["time_s"], record["current_a"], record["current_b"],
    record["voltage_a_v"], record["voltage_b_v"],
]), fmt="%.9g", delimiter=",", comments="", header=(
    "time_s,current_terminal_a_a,current_terminal_b_a,"
    "voltage_terminal_a_v,voltage_terminal_b_v"))

fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
axes[0].plot(record["time_s"] * 1e6, record["current_a"], linewidth=.8)
axes[0].axvline(estimate["arrival_a_s"] * 1e6, color="red", linestyle="--", label="first arrival")
axes[0].set_ylabel("Terminal A current (A)"); axes[0].legend()
axes[1].plot(record["time_s"] * 1e6, record["current_b"], linewidth=.8)
axes[1].axvline(estimate["arrival_b_s"] * 1e6, color="red", linestyle="--", label="first arrival")
axes[1].set_ylabel("Terminal B current (A)"); axes[1].set_xlabel("Time (µs)"); axes[1].legend()
fig.suptitle("Two-terminal traveling-wave fault records")
fig.tight_layout()
fig.savefig(DOCS / "waveforms.png", dpi=160)

print("metric,value,unit")
print(f"line_length,{config.length_km:.1f},km")
print(f"line_wave_velocity,{config.wave_velocity_m_s:.1f},m_per_s")
print(f"characteristic_impedance,{config.characteristic_impedance_ohm:.2f},ohm")
print(f"sample_rate,{config.sample_rate_hz:.1f},samples_per_s")
print(f"fault_resistance,{record['fault_resistance_ohm']:.1f},ohm")
print(f"true_fault_distance,{record['true_distance_km']:.4f},km")
print(f"estimated_fault_distance,{estimate['distance_km']:.4f},km")
print(f"location_error,{error_m:.2f},m")
print(f"error_per_percent_wave_speed_error,{estimate['error_per_percent_speed_m']:.0f},m")
print(f"terminal_a_arrival,{estimate['arrival_a_s'] * 1e6:.3f},microseconds")
print(f"terminal_b_arrival,{estimate['arrival_b_s'] * 1e6:.3f},microseconds")
print(f"arrival_quality_a,{estimate['quality_a']:.3f},ratio")
print(f"arrival_quality_b,{estimate['quality_b']:.3f},ratio")
errors = []
for distance_km in (10.0, 47.35, 100.0, 137.42, 190.0):
    for seed in range(5000, 5100):
        trial = simulate_fault(distance_km, fault_resistance_ohm=12000.0, config=config, seed=seed)
        found = locate_fault(trial["current_a"], trial["current_b"], config)
        errors.append(1000.0 * abs(found["distance_km"] - distance_km) if found["located"] else np.inf)
print(f"median_error_500_records,{np.median(errors):.1f},m")
print(f"95th_percentile_error_500_records,{np.percentile(errors, 95):.1f},m")
print(f"largest_error_500_records,{max(errors):.1f},m")
