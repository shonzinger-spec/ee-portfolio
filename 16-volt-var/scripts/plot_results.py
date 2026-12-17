"""Plot the 24 h OpenDSS Volt-VAR run and the controller droop curve."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from run_opendss import run
from voltvar import volt_var_q_kvar

readings = run()
hours = [r[0] for r in readings]
vmin = [r[1] for r in readings]
vmax = [r[2] for r in readings]

v = np.linspace(0.90, 1.10, 401)
q = [volt_var_q_kvar(float(x)) for x in v]

fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 6), gridspec_kw={"width_ratios": [1.5, 1]})
a1.fill_between(hours, vmin, vmax, alpha=0.25, color="tab:blue")
a1.plot(hours, vmax, "o-", color="tab:red", ms=4, label="max bus voltage")
a1.plot(hours, vmin, "o-", color="tab:blue", ms=4, label="min bus voltage")
a1.set_xlabel("Hour of day (h)"); a1.set_ylabel("Voltage (pu)")
a1.set_title("OpenDSS feeder, 2 PV systems under Volt-VAR control")
a1.grid(alpha=0.3); a1.legend(loc="center left", bbox_to_anchor=(0.0, 0.55))
a2.plot(v, q, color="tab:green")
a2.axhline(0, color="gray", lw=0.7)
a2.set_xlabel("Terminal voltage (pu)"); a2.set_ylabel("Requested reactive power (kvar)")
a2.set_title("Controller Volt-VAR droop curve"); a2.grid(alpha=0.3)
a2.legend(["volt_var_q_kvar()"], loc="upper right")
fig.tight_layout()
out = ROOT / "docs" / "img" / "volt_var_24h.png"
fig.savefig(out, dpi=150)
print("wrote", out)
