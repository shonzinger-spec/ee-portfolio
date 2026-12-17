"""Plot the N4SID demo: singular values, output fit and impulse responses.

Run from the project folder:  python3 scripts/plot_results.py
Uses the project's own scenario, identifier and simulator; nothing is hard-coded.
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

from n4sid.model import Plant, identify_n4sid, load_scenario, simulate  # noqa: E402


def markov(A, B, C, D, horizon):
    out, ap = [D], np.eye(A.shape[0])
    for _ in range(1, horizon):
        out.append(C @ ap @ B)
        ap = ap @ A
    return np.array(out)


def main() -> None:
    name, ref, u, y, cfg = load_scenario(ROOT / "examples" / "mimo_process.json")
    r = identify_n4sid(u, y, cfg)
    A, B, C, D = (np.asarray(r[k]) for k in "ABCD")
    # Free-run simulation of the identified model (coordinate independent).
    _, y_fit = simulate(Plant(A, B, C, D), u)
    t = np.arange(len(u)) * cfg.sample_time_s
    sv = np.asarray(r["singular_values"])[:12]
    h_true = markov(ref.A, ref.B, ref.C, ref.D, 16)
    h_fit = markov(A, B, C, D, 16)

    fig = plt.figure(figsize=(10, 6.5))
    gs = fig.add_gridspec(2, 2)
    ax = fig.add_subplot(gs[0, 0])
    ax.semilogy(np.arange(1, len(sv) + 1), sv, "o-")
    ax.axvline(cfg.order + 0.5, color="gray", ls="--", label=f"chosen order = {cfg.order}")
    ax.set_xlabel("singular value index")
    ax.set_ylabel("singular value (projected past)")
    ax.set_title("Hankel projection singular values")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[0, 1])
    k = np.arange(16)
    for i in range(2):
        for j in range(2):
            ax.plot(k, h_true[:, i, j], "o", ms=5, mfc="none", label=f"true h[{i+1},{j+1}]")
            ax.plot(k, h_fit[:, i, j], "-", lw=1.2, label=f"identified h[{i+1},{j+1}]")
    ax.set_xlabel("lag k (samples)")
    ax.set_ylabel("impulse response (output per input unit)")
    ax.set_title("Impulse response: synthetic plant vs identified")
    ax.legend(fontsize=6, ncol=2)
    ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[1, :])
    n = 300
    ax.plot(t[:n], y[:n, 0], color="C0", lw=1.0, label="measured y1 (noisy)")
    ax.plot(t[:n], y_fit[:n, 0], color="C3", lw=1.0, ls="--", label="identified model y1")
    ax.plot(t[:n], y[:n, 1], color="C2", lw=1.0, label="measured y2 (noisy)")
    ax.plot(t[:n], y_fit[:n, 1], color="C1", lw=1.0, ls="--", label="identified model y2")
    ax.set_xlabel("time (s)")
    ax.set_ylabel("output (arb. units)")
    ax.set_title("Measured outputs vs identified model driven by the same inputs")
    ax.legend(ncol=4, fontsize=8)
    ax.grid(alpha=0.3)
    fig.suptitle("MIMO N4SID identification of the synthetic 2-input 2-output plant")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "n4sid_identification.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
