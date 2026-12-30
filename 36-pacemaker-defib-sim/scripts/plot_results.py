"""Plot the ngspice transient written by sim/run_spice.sh (results/protection_*.csv).

Run from the project folder:
    ./sim/run_spice.sh && python3 scripts/plot_results.py   ->  docs/img/defib_protection.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
# The first microsecond is simulated with fine steps to show the gap firing.
first = np.loadtxt(ROOT / "results" / "protection_first_1us.csv")
rest = np.loadtxt(ROOT / "results" / "protection_waveform.csv")
data = np.vstack([first[first[:, 0] >= 1e-9], rest[rest[:, 0] > first[-1, 0]]])
t = data[:, 0]
v_surge, v_clamp1, v_amp = data[:, 1], data[:, 3], data[:, 5]

fig, ax = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True)
ax[0].semilogx(t, v_surge, label="Surge node v(surge)")
ax[0].set_ylabel("Voltage (V)")
ax[0].set_title("360 J capacitor discharge into spark-gap, isolation and silicon clamps (ngspice)")
ax[1].semilogx(t, v_clamp1, label="After isolation resistor v(clamp1)")
ax[1].semilogx(t, v_amp, color="tab:green", label="Sense amplifier input v(amp)")
ax[1].set_ylabel("Voltage (V)")
ax[1].set_xlabel("Time (s)")
for a in ax:
    a.grid(alpha=0.3, which="both")
    a.legend(loc="best", fontsize=9)
fig.tight_layout()
out = ROOT / "docs" / "img" / "defib_protection.png"
out.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(out, dpi=150)
print(f"Wrote {out}")
