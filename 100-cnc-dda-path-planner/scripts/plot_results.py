"""Plan the example path and plot the XY tool path and per-axis position vs time.

Usage (from the project folder): PYTHONPATH=. python scripts/plot_results.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from cncdda.io import load_config
from cncdda.planner import plan_path, quantize_steps

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    machine, waypoints, feed, accel = load_config(ROOT / "examples" / "path.json")
    plan = plan_path(machine, waypoints, feed, accel)
    spu = {a.name: a.steps_per_unit for a in machine.axes}
    t = [0.0] + [e.time_s for e in plan.events]
    pos = {n: [quantize_steps(waypoints[0][n], spu[n])] + [e.positions_steps[n] for e in plan.events] for n in spu}
    pos = {n: [v / spu[n] for v in vals] for n, vals in pos.items()}

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 6), gridspec_kw={"width_ratios": [1, 1.2]})
    a1.plot(pos["X"], pos["Y"], color="#1f77b4", lw=1.5, label="DDA pulse path (X-Y)")
    a1.plot([w["X"] for w in waypoints], [w["Y"] for w in waypoints], "ro", label="waypoints")
    a1.set(xlabel="X (mm)", ylabel="Y (mm)", title="Tool path from step events")
    a1.set_aspect("equal"); a1.grid(alpha=0.25); a1.legend(fontsize=8)
    for n in ("X", "Y", "Z"):
        a2.step(t, pos[n], where="post", label=n)
    a2.set(xlabel="Time (s)", ylabel="Axis position (mm)", title="Synchronized axis positions")
    a2.grid(alpha=0.25); a2.legend()
    fig.suptitle("Multi-axis DDA planner: example waypoint path (simulation)")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "dda_path.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
