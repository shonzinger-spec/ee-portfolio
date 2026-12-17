#!/usr/bin/env python3
"""Build scripts/trace_pump.c against src/pump_controller.c, run it, plot to docs/img/pump_state_trace.png."""
import csv, io, pathlib, subprocess, tempfile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = pathlib.Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as td:
    exe = pathlib.Path(td) / "trace_pump"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-pedantic", "-I", str(root / "include"),
                    str(root / "src/pump_controller.c"), str(root / "scripts/trace_pump.c"), "-o", str(exe)], check=True)
    out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
rows = list(csv.DictReader(io.StringIO(out)))
col = lambda n: [int(r[n]) for r in rows]
t = [x / 1000 for x in col("t_ms")]
FAULTS = ["NONE", "INVALID_CONFIG", "INVALID_FRAME", "SENSOR_STALE", "WATCHDOG", "BUBBLE",
          "PRESSURE_RANGE", "PRESSURE_DISAGREE", "LEAK"]
states = col("state"); faults = col("fault")

fig, ax = plt.subplots(3, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1.2, 1.2]})
ax[0].plot(t, col("pressure_a"), label="pressure A")
ax[0].plot(t, col("pressure_b"), label="pressure B")
ax[0].plot(t, [900 * b + 100 for b in col("bubble")], "r", lw=1, label="bubble input (scaled)")
ax[0].set_ylabel("pressure (ADC counts)"); ax[0].legend(loc="upper left", ncol=3, fontsize=8)
ax[1].step(t, states, where="post", color="k", label="state (0 IDLE, 1 RUN, 2 SAFE_SHUTDOWN)")
ax[1].set_yticks([0, 1, 2]); ax[1].set_yticklabels(["IDLE", "RUN", "SAFE"]); ax[1].set_ylabel("state")
prev = 0
for i, f in enumerate(faults):
    if f != prev and f != 0:
        ax[1].annotate(FAULTS[f], (t[i], 2), xytext=(t[i] + 0.03, 1.35), fontsize=8, arrowprops=dict(arrowstyle="->"))
    prev = f
ax[2].step(t, [m + 0.0 for m in col("motor_enable")], where="post", label="motor enable")
ax[2].step(t, [c * 0.5 - 1.6 for c in col("clamp_closed")], where="post", label="clamp closed (offset)")
ax[2].step(t, [a * 0.5 - 3.2 for a in col("alarm_latched")], where="post", label="alarm latched (offset)")
ax[2].set_yticks([]); ax[2].set_ylabel("outputs"); ax[2].set_xlabel("time (s)")
ax[2].set_ylim(-3.4, 2.2); ax[2].legend(loc="upper right", ncol=3, fontsize=8)
fig.suptitle("Pump safety state machine: scripted fault scenario, controller outputs")
fig.tight_layout()
(root / "docs/img").mkdir(parents=True, exist_ok=True)
fig.savefig(root / "docs/img/pump_state_trace.png", dpi=150)
