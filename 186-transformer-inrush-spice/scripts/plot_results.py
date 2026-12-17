#!/usr/bin/env python3
"""Plot figures from the existing `python3 inrush.py --out output/demo --work-dir output/ngspice` run (no new Ngspice run).

Writes docs/img/inrush_waveforms.png (30 deg closing, 0.8 pu residual: winding current and one-cycle RMS of tap 1)
and docs/img/inrush_sweep.png (peak winding current and worst tap sag vs. closing angle, from output/demo/summary.json).
Run the README command first if output/ is missing.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from inrush import Transformer, _window_rms, read_trace  # noqa: E402

summary = json.loads((root / "output/demo/summary.json").read_text())
cfg = Transformer()
out = root / "docs/img"
out.mkdir(parents=True, exist_ok=True)

# Figure 1: waveforms from the 30 degree Ngspice trace
trace = root / "output/ngspice/case_angle_30_res_0.80.dat"
header, m = read_trace(trace)
col = {name.lower(): i for i, name in enumerate(header)}
t = m[:, 0]
step = (t[-1] - t[0]) / (len(t) - 1)  # mean sample step (first sample is a 0.1 us startup point)
window = int(round(1.0 / cfg.frequency_hz / step))
fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
for ph in "ABC":
    ax[0].plot(t, m[:, col[f"i(vtx{ph.lower()})"]], lw=0.7, label=f"phase {ph} winding current")
ax[0].axvline(cfg.closing_time_s, color="k", ls=":", lw=1)
ax[0].set_ylabel("winding current (A)"); ax[0].legend(loc="upper right", fontsize=8)
for ph in "ABC":
    rms = _window_rms(m[:, col[f"v(tap1_{ph.lower()})"]], window)
    ax[1].plot(t[window - 1:], rms, label=f"tap 1, phase {ph}")
ax[1].axvline(cfg.closing_time_s, color="k", ls=":", lw=1, label="breaker closes")
ax[1].set_ylabel("tap 1 one-cycle RMS (V)"); ax[1].set_xlabel("time (s)")
ax[1].set_xlim(0.0, 0.6); ax[1].legend(loc="lower right", fontsize=8)
fig.suptitle("2.5 MVA transformer energization, 30 deg closing, 0.8 pu residual flux (Ngspice)")
fig.tight_layout()
fig.savefig(out / "inrush_waveforms.png", dpi=150)
plt.close(fig)

# Figure 2: sweep over closing angle
comp = summary["comparison"]
ang = [s["closing_angle_deg"] for s in comp]
fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
ax[0].plot(ang, [s["peak_winding_current_pu"] for s in comp], "o-", color="C3")
ax[0].set_ylabel("peak winding I (pu)")
ax[1].plot(ang, [s["maximum_tap_sag_pct"] for s in comp], "s-", color="C0")
ax[1].set_ylabel("worst tap sag (%)"); ax[1].set_xlabel("breaker closing angle (deg)")
for a in ax: a.grid(alpha=0.3)
fig.suptitle("Inrush current and tap sag vs. closing angle, 0.8 pu residual flux (Ngspice sweep)")
fig.tight_layout()
fig.savefig(out / "inrush_sweep.png", dpi=150)
