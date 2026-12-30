"""Optimize relay settings and write a fault-by-fault coordination matrix."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from relay_coord.coordination import (RelaySettings, coordination_matrix,
                                      highest_coordinated_current_a,
                                      operate_time_s, optimize_settings,
                                      pickup_multiple)
from relay_coord.scenarios import BACKUP_RELAY, FAULTS, PRIMARY_RELAY

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
margin_required = 0.30
# Deliberately miscoordinated baseline used to show the detection feature.
baseline = coordination_matrix(
    FAULTS, PRIMARY_RELAY, BACKUP_RELAY,
    RelaySettings(6.5, 1.0), RelaySettings(3.5, 0.5), margin_required)
primary_settings, backup_settings = optimize_settings(
    FAULTS, PRIMARY_RELAY, BACKUP_RELAY, margin_required)
optimized = coordination_matrix(
    FAULTS, PRIMARY_RELAY, BACKUP_RELAY,
    primary_settings, backup_settings, margin_required)

rows = []
for case, result in zip(FAULTS, optimized):
    rows.append([
        case.symmetrical_current_primary_a,
        pickup_multiple(case.symmetrical_current_primary_a, PRIMARY_RELAY, primary_settings),
        operate_time_s(case.symmetrical_current_primary_a, PRIMARY_RELAY, primary_settings),
        pickup_multiple(case.symmetrical_current_primary_a, BACKUP_RELAY, backup_settings),
        operate_time_s(case.symmetrical_current_primary_a, BACKUP_RELAY, backup_settings),
        result["coordination_margin_s"],
        1.0 if result["coordinated"] else 0.0,
    ])
np.savetxt(DOCS / "coordination_matrix.csv", np.asarray(rows), delimiter=",", comments="",
           header="fault_current_primary_a,primary_psm,primary_trip_s,backup_psm,backup_trip_s,"
                  "coordination_margin_s,coordinated")

fault_current = np.logspace(3, 4, 200)
primary_time = np.array([operate_time_s(i, PRIMARY_RELAY, primary_settings)
                         for i in fault_current])
backup_time = np.array([operate_time_s(i, BACKUP_RELAY, backup_settings)
                        for i in fault_current])
fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
axes[0].loglog(fault_current, primary_time, label="feeder main")
axes[0].loglog(fault_current, backup_time, label="upstream backup")
limit = highest_coordinated_current_a(PRIMARY_RELAY, BACKUP_RELAY, primary_settings, backup_settings,
                                      FAULTS[0].symmetrical_current_primary_a, margin_required)
axes[0].axvspan(limit, fault_current[-1], color="tab:red", alpha=0.12,
                label=f"margin below {margin_required:.2f} s")
axes[0].set_xlabel("Symmetrical fault current (A)"); axes[0].set_ylabel("Operate time (s)")
axes[0].grid(True, which="both", alpha=.3); axes[0].legend()
labels = [case.name for case in FAULTS]
base_margin = [row["coordination_margin_s"] for row in baseline]
opt_margin = [row["coordination_margin_s"] for row in optimized]
positions = np.arange(len(labels))
axes[1].bar(positions - .18, base_margin, width=.36, label="baseline")
axes[1].bar(positions + .18, opt_margin, width=.36, label="optimized")
axes[1].axhline(margin_required, color="red", linestyle="--", label="required margin")
axes[1].set_xticks(positions, labels, rotation=20, ha="right")
axes[1].set_ylabel("Backup minus primary time (s)"); axes[1].legend()
fig.tight_layout()
fig.savefig(DOCS / "coordination_plot.png", dpi=160)

print("metric,value,unit")
print(f"margin_holds_up_to,{limit:.0f},A_primary")
print(f"fault_scenarios,{len(FAULTS)},count")
print(f"required_margin,{margin_required:.3f},s")
print(f"primary_pickup,{primary_settings.pickup_secondary_a:.2f},A_secondary")
print(f"primary_tds,{primary_settings.tds:.2f},dimensionless")
print(f"backup_pickup,{backup_settings.pickup_secondary_a:.2f},A_secondary")
print(f"backup_tds,{backup_settings.tds:.2f},dimensionless")
print(f"baseline_coordinated,{sum(row['coordinated'] for row in baseline)}/{len(baseline)},faults")
print(f"optimized_coordinated,{sum(row['coordinated'] for row in optimized)}/{len(optimized)},faults")
print(f"minimum_optimized_margin,{min(row['coordination_margin_s'] for row in optimized):.4f},s")
