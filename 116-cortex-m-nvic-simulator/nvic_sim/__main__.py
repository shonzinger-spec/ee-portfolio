import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from .model import Arrival, IRQ, NVICConfig, as_dict, simulate, summary

COLORS = {"waiting": "#e8c9a0", "entry": "#8a94a6", "handler": "#1b66a8", "return": "#c3c9d3"}


def plot(config: NVICConfig, result, path: Path) -> None:
    rows = {name: i for i, name in enumerate(sorted(config.irqs, key=lambda n: -config.irqs[n].preempt_priority))}
    fig, ax = plt.subplots(figsize=(11, 4.2))
    for s in result.services:
        ax.barh(rows[s.irq], s.latency, left=s.requested, height=.3, color=COLORS["waiting"])
        ax.text(s.started + 1, rows[s.irq] + .33, f"waited {s.latency}", fontsize=8)
    for s in result.segments:
        row = rows[s["irq"]] if s["irq"] is not None else -1
        ax.barh(row, s["end"] - s["start"], left=s["start"], height=.5, color=COLORS[s["doing"]])
    for a in config.arrivals:
        ax.plot(a.cycle, rows[a.irq] - .36, "^", color="black", markersize=6)
    ax.set_yticks([-1, *rows.values()], ["main program", *(f"{n} (priority {config.irqs[n].preempt_priority})" for n in rows)])
    ax.set_xlim(left=min([a.cycle for a in config.arrivals], default=0) - .02 * result.end_cycle)
    ax.set(xlabel="Processor cycle", title="What the processor does, and how long each request waits")
    ax.legend([ax.plot([], [], "^", color="black")[0], *(Patch(color=c) for c in COLORS.values())],
              ["request", "waiting", "entering", "running", "returning"], loc="upper right", fontsize=8)
    ax.grid(axis="x", alpha=.3)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cortex-M interrupt priority and preemption simulator")
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent / "examples/scenario.json")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        raw = json.loads(args.input.read_text())
        names = [x["name"] for x in raw["irqs"]]
        if len(set(names)) != len(names):
            raise ValueError("interrupt names must be unique")
        config = NVICConfig({x["name"]: IRQ(**x) for x in raw["irqs"]}, [Arrival(**x) for x in raw["arrivals"]],
                            **{k: v for k, v in raw.items() if k not in ("irqs", "arrivals")})
        result = simulate(config)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "trace.json").write_text(json.dumps(as_dict(config, result), indent=2) + "\n")
    plot(config, result, args.output / "latency_timeline.png")
    print(json.dumps(summary(config, result), indent=2))


if __name__ == "__main__":
    main()
