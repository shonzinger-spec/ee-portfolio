"""Plot the feeder with and without Volt-VAR control, and the reactive power behind it."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from run_opendss import CONTROLLER, run
from voltvar import volt_var_q_kvar

on, off = run(True), run(False)
hours = [r.hour for r in on]
v = np.linspace(0.90, 1.10, 401)

fig = plt.figure(figsize=(11, 6.5))
grid = fig.add_gridspec(2, 2, width_ratios=[1.6, 1], height_ratios=[1.3, 1])
a1 = fig.add_subplot(grid[0, 0]); a2 = fig.add_subplot(grid[1, 0], sharex=a1); a3 = fig.add_subplot(grid[:, 1])
a1.plot(hours, [r.end_bus_pu for r in on], "o-", color="tab:blue", ms=4, label="with Volt-VAR")
a1.plot(hours, [r.end_bus_pu for r in off], "o--", color="tab:red", ms=4, label="without")
a1.axhspan(CONTROLLER.v2_pu, CONTROLLER.v3_pu, color="tab:green", alpha=0.12, label="deadband")
a1.set_ylabel("Voltage at bus5 (pu)"); a1.set_title("OpenDSS feeder, far-end voltage"); a1.grid(alpha=0.3); a1.legend(fontsize=8)
a2.plot(hours, [r.q_kvar[1] for r in on], "o-", color="tab:purple", ms=4, label="PV2 delivered")
a2.plot(hours, [r.requested_kvar[1] for r in on], ":", color="black", label="PV2 requested")
a2.axhline(0, color="gray", lw=0.7)
a2.set_xlabel("Hour of day (h)"); a2.set_ylabel("Reactive power (kvar)"); a2.grid(alpha=0.3); a2.legend(fontsize=8)
a3.plot(v, [volt_var_q_kvar(float(x), CONTROLLER) for x in v], color="tab:green")
a3.axhline(0, color="gray", lw=0.7)
a3.set_xlabel("Terminal voltage (pu)"); a3.set_ylabel("Requested reactive power (kvar)")
a3.set_title("Volt-VAR droop curve"); a3.grid(alpha=0.3)
fig.tight_layout()
out = ROOT / "docs" / "img" / "volt_var_24h.png"
fig.savefig(out, dpi=150)
print("wrote", out.relative_to(ROOT))
