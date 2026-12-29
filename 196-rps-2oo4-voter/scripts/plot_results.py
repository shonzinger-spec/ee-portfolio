"""Build the project's C voter with a scripted 1 ms scenario, capture its CSV trace, plot it.

Run from the project folder: python3 scripts/plot_results.py  ->  docs/img/voter_trace.png
"""
import csv
import io
import subprocess
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]


def run_trace() -> list[dict[str, int]]:
    with tempfile.TemporaryDirectory(prefix="rps-trace-") as tmp:
        exe = Path(tmp) / "trace_demo"
        subprocess.run(
            ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic", "-O2",
             "-I", str(ROOT), str(ROOT / "rps_2oo4.c"), str(ROOT / "scripts" / "trace_demo.c"),
             "-o", str(exe)],
            check=True,
        )
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
    return [{k: int(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(out))]


def main() -> None:
    rows = run_trace()
    t = [r["t_ms"] for r in rows]
    fig, ax = plt.subplots(4, 1, figsize=(10, 8), sharex=True,
                           gridspec_kw={"height_ratios": [3, 1.5, 1.5, 1.5]})
    for i in range(4):
        ax[0].plot(t, [r[f"p{i}"] for r in rows], lw=1.2, label=f"Pressure ch{i}")
    ax[0].axhline(800, color="k", ls="--", label="Pressure high trip (800 counts)")
    ax[0].set_ylabel("Pressure (raw counts)")
    ax[0].set_ylim(450, 1250)
    ax[1].set_ylim(-0.1, 3.0)
    ax[2].set_ylim(-0.1, 1.9)
    ax[1].step(t, [r["p_votes"] for r in rows], where="post", label="Pressure votes")
    ax[1].step(t, [r["f_votes"] for r in rows], where="post", label="Flow votes")
    ax[1].set_ylabel("Votes (count)")
    ax[2].step(t, [bin(r["p_fault_mask"]).count("1") for r in rows], where="post",
               label="Pressure channels flagged faulty")
    ax[2].step(t, [bin(r["f_fault_mask"]).count("1") for r in rows], where="post",
               label="Flow channels flagged faulty")
    ax[2].set_ylabel("Faulty channels (count)")
    ax[3].step(t, [r["scram"] for r in rows], where="post", color="tab:red", label="Scram latched")
    ax[3].step(t, [r["reset_req"] for r in rows], where="post", color="tab:green",
               label="Manual reset request")
    ax[3].set_ylabel("State (0/1)")
    ax[3].set_ylim(-0.1, 1.9)
    ax[3].set_xlabel("Time (ms)")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend(loc="upper left", fontsize=8, ncol=2)
    ax[0].set_title("2oo4 voter C code on a scripted 1 ms scenario: start-up reset, spike, dropout, excursion, reset")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "voter_trace.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
