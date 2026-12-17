#!/usr/bin/env python3
"""Build scripts/trace_ekf.c against src/q16_ekf.c, run it, and plot the EKF trace to docs/img/ekf_tracking.png."""
import csv, io, pathlib, subprocess, tempfile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = pathlib.Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as td:
    exe = pathlib.Path(td) / "trace_ekf"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-pedantic", "-I", str(root / "include"),
                    str(root / "src/q16_ekf.c"), str(root / "scripts/trace_ekf.c"), "-o", str(exe)], check=True)
    out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
rows = list(csv.DictReader(io.StringIO(out)))
col = lambda n: [float(r[n]) for r in rows]
k = col("k")
fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
ax[0].plot(k, col("z0"), ".", color="0.6", label="measurement z0")
ax[0].plot(k, col("truth_offset"), "k--", label="true offset")
ax[0].plot(k, col("est_offset"), "C0", label="EKF estimate")
ax[0].set_ylabel("offset (uV)"); ax[0].legend(loc="upper left")
ax[1].plot(k, col("truth_drift"), "k--", label="true drift")
ax[1].plot(k, col("est_drift"), "C1", label="EKF estimate")
ax[1].set_ylabel("drift (uV/sample)"); ax[1].set_xlabel("update step k"); ax[1].legend(loc="upper right")
fig.suptitle("Q16.16 fixed-point EKF tracking offset and drift (100 synthetic updates)")
fig.tight_layout()
(root / "docs/img").mkdir(parents=True, exist_ok=True)
fig.savefig(root / "docs/img/ekf_tracking.png", dpi=150)
