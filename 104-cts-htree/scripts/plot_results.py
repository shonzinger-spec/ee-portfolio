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

from cts_htree.model import Buffer, Design, Sink, analyze, balanced_tree, optimize

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    raw = json.loads((ROOT / "examples" / "die.json").read_text())
    buffers = tuple(Buffer(**b) for b in raw["buffers"])
    design = Design(raw["width_um"], raw["height_um"], tuple(Sink(**s) for s in raw["sinks"]),
                    raw["wire_resistance_ohm_per_um"], raw["wire_capacitance_ff_per_um"],
                    raw["driver_resistance_ohm"], buffers)
    result = optimize(design, raw.get("skew_target_ps", 1.0), raw.get("max_buffer_depth", 3))
    simple = optimize(design, raw.get("skew_target_ps", 1.0), raw.get("max_buffer_depth", 3), balanced=False)
    by_name = {b.name: b for b in buffers}
    by_level = {int(k): by_name[v] for k, v in result["buffer_by_level"].items()}
    graph = balanced_tree(design, by_level)
    arrivals = analyze(graph, design, by_level)["sink_arrival_ps"]

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(10, 6), gridspec_kw={"width_ratios": [1.5, 1]})
    for u, v in graph.edges:
        x1, y1 = graph.nodes[u]["x_um"], graph.nodes[u]["y_um"]
        x2, y2 = graph.nodes[v]["x_um"], graph.nodes[v]["y_um"]
        detour = graph.edges[u, v]["detour_um"] > 1
        ax.plot([x2, x1, x1], [y2, y2, y1], color="#d97706" if detour else "0.45", lw=1)  # Manhattan L route
    ax.plot([], [], color="#d97706", lw=1, label="wire with a detour (not drawn)")
    hubs = [n for n, d in graph.nodes(data=True) if d["kind"] == "hub"]
    sinks = [n for n, d in graph.nodes(data=True) if d["kind"] == "sink"]
    buf_hubs = [n for n in hubs if graph.nodes[n]["level"] in by_level]
    ax.scatter([graph.nodes[n]["x_um"] for n in hubs], [graph.nodes[n]["y_um"] for n in hubs],
               c="0.3", s=18, zorder=3, label="tree hub")
    ax.scatter([graph.nodes[n]["x_um"] for n in buf_hubs], [graph.nodes[n]["y_um"] for n in buf_hubs],
               marker="s", s=60, facecolors="none", edgecolors="#d62728", zorder=4,
               label="hub with buffer (best candidate)")
    ax.scatter([graph.nodes[n]["x_um"] for n in sinks], [graph.nodes[n]["y_um"] for n in sinks],
               c="#1f77b4", s=90, zorder=5, edgecolors="k", label="sink")
    for n in sinks:
        ax.annotate(graph.nodes[n]["sink_name"], (graph.nodes[n]["x_um"], graph.nodes[n]["y_um"]),
                    textcoords="offset points", xytext=(6, 6), fontsize=8)
    ax.plot(graph.nodes["root"]["x_um"], graph.nodes["root"]["y_um"], "r*", ms=14, zorder=6, label="clock root")
    ax.set(xlim=(0, design.width_um), ylim=(0, design.height_um), xlabel="x (um)", ylabel="y (um)",
           title="Balanced tree on the die")
    ax.set_aspect("equal"); ax.grid(alpha=0.25); ax.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)

    names = sorted(arrivals)
    vals = [arrivals[n] for n in names]
    before = [simple["sink_arrival_ps"][n] for n in names]
    place = range(len(names))
    bx.bar([p - 0.2 for p in place], before, 0.4, color="#9aa5b1", label=f"simple tree: {simple['skew_ps']:.2f} ps apart")
    bx.bar([p + 0.2 for p in place], vals, 0.4, color="#1f77b4", label=f"balanced tree: {result['skew_ps']:.2f} ps apart")
    bx.set_xticks(list(place), names)
    bx.set_ylim(min(before + vals) - 3, max(before + vals) + 4)
    bx.set(xlabel="Sink", ylabel="Elmore arrival time (ps), axis truncated", title="Sink arrival times")
    bx.grid(alpha=0.25, axis="y"); bx.legend(fontsize=8)
    fig.suptitle("Clock tree with the best buffer choice, before parts vary from chip to chip")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "htree_arrivals.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
