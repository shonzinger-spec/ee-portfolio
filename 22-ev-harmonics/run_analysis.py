"""Analyze the fleet at a synthetic PCC and size a candidate tuned shunt filter."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from power_quality import (FleetConfig, PCCConfig, apply_filter, build_fleet_waveform,
                           distortion_metrics, evaluate_current_limits,
                           harmonic_spectrum, ieee519_limits, size_shunt_filter,
                           source_current_share, worst_case_rms)

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
fleet = FleetConfig()
pcc = PCCConfig()
time_s, current_a, fundamental_component_a = build_fleet_waveform(fleet)
sample_rate_hz = fleet.fundamental_hz * fleet.samples_per_cycle
spectrum = harmonic_spectrum(current_a, fleet.fundamental_hz, sample_rate_hz)
switching_spectrum = harmonic_spectrum(current_a, fleet.fundamental_hz, sample_rate_hz,
                                      maximum_order=400)
switching_order = int(round(fleet.switching_hz / fleet.fundamental_hz))
limits = ieee519_limits(pcc.short_circuit_current_a, fleet.maximum_demand_current_a,
                        pcc.nominal_voltage_kv)
baseline = evaluate_current_limits(spectrum, fleet.maximum_demand_current_a, limits)
filter_design = size_shunt_filter(spectrum, fleet.voltage_ll_v, fleet.fundamental_hz,
                                  pcc.short_circuit_current_a,
                                  source_resistance_ratio=pcc.source_resistance_ratio)
filtered_spectrum = apply_filter(spectrum, filter_design, pcc.short_circuit_current_a,
                                 source_resistance_ratio=pcc.source_resistance_ratio)
filtered = evaluate_current_limits(filtered_spectrum, fleet.maximum_demand_current_a, limits)
metrics = distortion_metrics(spectrum, fleet.maximum_demand_current_a)
filtered_metrics = distortion_metrics(filtered_spectrum, fleet.maximum_demand_current_a)
worst_tdd = 100 * worst_case_rms(spectrum, filter_design, pcc.short_circuit_current_a,
                                 pcc.source_resistance_ratio) / fleet.maximum_demand_current_a
sweep = np.linspace(2, 10, 8001)
share = source_current_share(sweep, filter_design, pcc.short_circuit_current_a, pcc.source_resistance_ratio)

rows = []
for order in range(1, 51):
    rows.append([order, spectrum[order], filtered_spectrum[order],
                 100 * spectrum[order] / fleet.maximum_demand_current_a,
                 limits["order_band_limits_percent_il"][0] if order == 1 else
                 baseline["individual"][order]["limit_percent_il"],
                 1.0 if order == 1 or baseline["individual"][order]["pass"] else 0.0,
                 1.0 if order == 1 or filtered["individual"][order]["pass"] else 0.0])
np.savetxt(DOCS / "harmonic_matrix.csv", np.asarray(rows), delimiter=",", comments="",
           header="harmonic_order,baseline_current_rms_a,filtered_current_rms_a,"
                  "baseline_percent_il,limit_percent_il,baseline_pass,filtered_pass")

fig, axes = plt.subplots(3, 1, figsize=(10, 9))
cycle_samples = fleet.samples_per_cycle * 2
axes[0].plot(time_s[:cycle_samples], current_a[:cycle_samples], linewidth=.8)
axes[0].set_ylabel("PCC current (A)"); axes[0].set_title("Aggregate EV fleet current, two cycles")
orders = np.arange(2, 51)
axes[1].stem(orders, [spectrum[order] for order in orders], basefmt=" ")
axes[1].set_ylabel("Harmonic current (A RMS)"); axes[1].set_title("Baseline harmonic spectrum")
axes[2].plot(orders, [100 * spectrum[order] / fleet.maximum_demand_current_a for order in orders],
             label="baseline")
axes[2].plot(orders, [100 * filtered_spectrum[order] / fleet.maximum_demand_current_a
                      for order in orders], label="LC candidate")
axes[2].set_xlabel("Harmonic order"); axes[2].set_ylabel("Percent of IL"); axes[2].legend()
fig.tight_layout()
fig.savefig(DOCS / "harmonics.png", dpi=160)

print("metric,value,unit")
print(f"charger_count,{fleet.charger_count},units")
print(f"charger_power,{fleet.charger_power_kw:.1f},kW_each")
print(f"maximum_demand_current,{fleet.maximum_demand_current_a:.4f},A")
print(f"switching_frequency,{fleet.switching_hz:.1f},Hz")
print(f"interleaved_carrier_order,{switching_order},harmonic")
print(f"aggregate_carrier_rms,{switching_spectrum[switching_order]:.4f},A")
print(f"short_circuit_current,{pcc.short_circuit_current_a:.1f},A")
print(f"isc_il_ratio,{limits['isc_il_ratio']:.4f},ratio")
print(f"thdi_baseline,{metrics['thd_percent']:.4f},percent")
print(f"tdd_baseline,{baseline['tdd_percent']:.4f},percent")
print(f"tdd_limit_screen,{baseline['tdd_limit_percent']:.2f},percent")
print(f"tdd_filtered,{filtered['tdd_percent']:.4f},percent")
print(f"tdd_filtered_worst_case,{worst_tdd:.4f},percent")
print(f"filter_supplied_reactive_power,{filter_design.supplied_kvar:.1f},kvar_three_phase")
print(f"resonance_order,{sweep[share.argmax()]:.3f},harmonic")
print(f"resonance_amplification,{share.max():.2f},ratio")
print(f"filter_tuned_order,{filter_design.tuned_order:.2f},harmonic")
print(f"filter_kvar,{filter_design.kvar:.1f},kvar_three_phase")
print(f"filter_capacitance,{filter_design.capacitance_f:.8f},F_per_phase")
print(f"filter_inductance,{filter_design.inductance_h:.8f},H_per_phase")
print(f"filter_series_resistance,{filter_design.resistance_ohm:.6f},ohm_per_phase")
print(f"individual_harmonics_pass_baseline,{baseline['all_individual_pass']},boolean")
print(f"tdd_pass_baseline,{baseline['tdd_pass']},boolean")
print(f"tdd_pass_filtered,{filtered['tdd_pass']},boolean")
print(f"thdi_filtered,{filtered_metrics['thd_percent']:.4f},thdi_percent")
