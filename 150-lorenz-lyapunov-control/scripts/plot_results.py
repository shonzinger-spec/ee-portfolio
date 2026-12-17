"""Plot the Lorenz Lyapunov-control demo (states, Lyapunov function, control input).

Run from the project folder:  python3 scripts/plot_results.py
Runs the project's own simulate() on examples/lorenz.json.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lorenz.model import load_scenario, simulate  # noqa: E402


def main() -> None:
    _, cfg = load_scenario(ROOT / "examples" / "lorenz.json")
    tr = simulate(cfg)["trace"]
    t, x, y, z, v, u, on = (tr[:, i] for i in range(7))
    fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    for a in ax:
        a.axvline(cfg.control_start_s, color="gray", ls="--", lw=1)
        a.grid(alpha=0.3)
    ax[0].plot(t, x, label="x", lw=0.9)
    ax[0].plot(t, y, label="y", lw=0.9)
    ax[0].plot(t, z, label="z", lw=0.9)
    ax[0].set_ylabel("state (dimensionless)")
    ax[0].legend(ncol=3, loc="upper right")
    ax[0].set_title("Lorenz states: open loop, then Lyapunov feedback on x from the dashed line")
    ax[1].semilogy(t, v + 1e-12, color="C3")
    ax[1].set_ylabel("V = 0.5|q|^2 (+1e-12)")
    ax[2].plot(t, u, color="C2", lw=0.9)
    ax[2].set_ylabel("control input u")
    ax[2].set_xlabel("time (s)")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "lorenz_control.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
