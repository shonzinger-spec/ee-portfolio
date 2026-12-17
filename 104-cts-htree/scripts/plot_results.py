"""Build the example H-tree, optimize buffers, and plot the layout and sink arrival times.

Usage (from the project folder): PYTHONPATH=. python scripts/plot_results.py
Requires matplotlib (pip install matplotlib).
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from cts_htree.model import Buffer, Design, Sink, analyze, build_htree, optimize

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    raw = json.loads((ROOT / "examples" / "die.json").read_text())
    buffers = tuple(Buffer(**b) for b in raw["buffers"])
    design = Design(raw["width_um"], raw["height_um"], tuple(Sink(**s) for s in raw["sinks"]),
                    raw["wire_resistance_ohm_per_um"], raw["wire_capacitance_ff_per_um"],
                    raw["driver_resistance_ohm"], buffers)
    result = optimize(design, raw.get("skew_target_ps", 1.0), raw.get("max_buffer_depth", 3))
    graph = build_htree(design)
    by_name = {b.name: b for b in buffers}
    by_level = {int(k): by_name[v] for k, v in result["buffer_by_level"].items()}
    arrivals = analyze(graph, design, by_level)["sink_arrival_ps"]

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(10, 6), gridspec_kw={"width_ratios": [1.5, 1]})
    for u, v in graph.edges:
        x1, y1 = graph.nodes[u]["x_um"], graph.nodes[u]["y_um"]
        x2, y2 = graph.nodes[v]["x_um"], graph.nodes[v]["y_um"]
        ax.plot([x1, x2, x2], [y1, y1, y2], color="0.45", lw=1)  # Manhattan L route
    hubs = [n for n, d in graph.nodes(data=True) if d["kind"] == "hub"]
    sinks = [n for n, d in graph.nodes(data=True) if d["kind"] == "sink"]
    buf_hubs = [n for n in hubs if graph.nodes[n]["level"] in by_level]
    ax.scatter([graph.nodes[n]["x_um"] for n in hubs], [graph.nodes[n]["y_um"] for n in hubs],
               c="0.3", s=18, zorder=3, label="tree hub")
    ax.scatter([graph.nodes[n]["x_um"] for n in buf_hubs], [graph.nodes[n]["y_um"] for n in buf_hubs],
               marker="s", s=60, facecolors="none", edgecolors="#d62728", zorder=4,
               label="hub with buffer (best candidate)")
    sc = ax.scatter([graph.nodes[n]["x_um"] for n in sinks], [graph.nodes[n]["y_um"] for n in sinks],
                    c=[arrivals[graph.nodes[n]["sink_name"]] for n in sinks], cmap="viridis",
                    s=90, zorder=5, edgecolors="k", label="sink (colour = arrival)")
    for n in sinks:
        ax.annotate(graph.nodes[n]["sink_name"], (graph.nodes[n]["x_um"], graph.nodes[n]["y_um"]),
                    textcoords="offset points", xytext=(6, 6), fontsize=8)
    ax.plot(graph.nodes["root"]["x_um"], graph.nodes["root"]["y_um"], "r*", ms=14, zorder=6, label="clock root")
    ax.set(xlim=(0, design.width_um), ylim=(0, design.height_um), xlabel="x (um)", ylabel="y (um)",
           title="H-tree routing on the die")
    ax.set_aspect("equal"); ax.grid(alpha=0.25); ax.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.colorbar(sc, ax=ax, fraction=0.04, label="Elmore arrival (ps)")

    names = sorted(arrivals)
    vals = [arrivals[n] for n in names]
    bx.bar(names, vals, color="#1f77b4", label="sink arrival")
    bx.axhline(max(vals), color="#d62728", ls="--", lw=1, label=f"max {max(vals):.2f} ps")
    bx.axhline(min(vals), color="#2ca02c", ls="--", lw=1, label=f"min {min(vals):.2f} ps")
    bx.set_ylim(min(vals) - 3, max(vals) + 2)
    bx.set(xlabel="Sink", ylabel="Elmore arrival time (ps), axis truncated", title="Sink arrival times")
    bx.grid(alpha=0.25, axis="y"); bx.legend(fontsize=8)
    fig.suptitle("RC clock H-tree: layout and sink arrivals with the best buffer choice")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "htree_arrivals.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
