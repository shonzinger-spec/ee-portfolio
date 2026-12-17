#!/usr/bin/env python3
"""Run `make sim` (builds sim/hvil_sim.c against src/hvil_monitor.c) and plot its CSV to docs/img/hvil_state_trace.png."""
import csv, pathlib, subprocess
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = pathlib.Path(__file__).resolve().parent.parent
subprocess.run(["make", "sim"], cwd=root, check=True)
rows = list(csv.DictReader(open(root / "output/hvil_sim.csv")))
t = [int(r["time_us"]) / 1000 for r in rows]
state = [int(r["state"]) for r in rows]
acc = [int(r["accepted_edges"]) for r in rows]
rej = [int(r["rejected_edges"]) for r in rows]
last_edge = t[[i for i in range(1, len(acc)) if acc[i] != acc[i - 1]][-1]]
broken_t = t[state.index(2)]

fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [1, 1.4]})
ax[0].step(t, state, where="post", color="k")
ax[0].set_yticks([0, 1, 2]); ax[0].set_yticklabels(["UNQUALIFIED", "HEALTHY", "BROKEN"])
ax[0].set_ylabel("monitor state")
ax[1].step(t, acc, where="post", label="accepted edges")
ax[1].step(t, rej, where="post", label="rejected edges")
for a in ax:
    a.axvline(last_edge - 0.5, color="C3", ls=":", lw=1)   # edge stimulus stops (last edge timestamp = tick start)
    a.axvline(broken_t, color="C2", ls="--", lw=1)
ax[1].annotate("last edge applied\n(%.1f ms)" % (last_edge - 0.5), (last_edge - 0.5, 4), xytext=(4.8, 2),
               arrowprops=dict(arrowstyle="->"), fontsize=9)
ax[1].annotate("state = BROKEN\n(%.1f ms)" % broken_t, (broken_t, 10), xytext=(broken_t + 0.4, 5),
               arrowprops=dict(arrowstyle="->"), fontsize=9)
ax[1].set_ylabel("edge count"); ax[1].set_xlabel("time (ms)"); ax[1].legend(loc="center left")
fig.suptitle("EV HVIL edge-capture monitor: 1 kHz loop with waveform stopping (500 us ticks)")
fig.tight_layout()
(root / "docs/img").mkdir(parents=True, exist_ok=True)
fig.savefig(root / "docs/img/hvil_state_trace.png", dpi=150)
