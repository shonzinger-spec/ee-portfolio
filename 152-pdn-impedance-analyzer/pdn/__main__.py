from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .model import Network, analyze, load_network, summary


def plot(path: Path, name: str, network: Network, result: dict) -> None:
    f = result["frequency_hz"]
    fig, ax = plt.subplots(figsize=(10, 6))
    for label, z in result["branch_impedances"].items():
        ax.loglog(f, abs(z), lw=.9, alpha=.6, label=label)
    ax.loglog(f, result["impedance_ohm"], color="black", lw=2.2, label="all together")
    if network.target_impedance_ohm is not None:
        ax.axhline(network.target_impedance_ohm, color="#b22222", ls="--", label="target")
    for band in result["bands_over_target"]:
        ax.axvspan(band["from_hz"], band["to_hz"], color="#b22222", alpha=.1)
    for p in result["peaks"]:
        ax.plot(p["frequency_hz"], p["impedance_ohm"], "o", color="#df6b00", zorder=3)
        ax.annotate(f"{p['frequency_hz'] / 1e6:.3g} MHz\n{p['impedance_ohm'] * 1000:.3g} mΩ", (p["frequency_hz"], p["impedance_ohm"]),
                    xytext=(0, 10), textcoords="offset points", fontsize=8, ha="center")
    ax.set(xlabel="Frequency (Hz)", ylabel="Impedance (Ω)", title=f"{name}: peaks and ranges over the target", ylim=(1e-3, 10))
    ax.grid(True, which="both", alpha=.2)
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lumped PDN impedance screening model (not a field solver).")
    parser.add_argument("--network", type=Path, default=Path(__file__).resolve().parents[1] / "examples/board.json")
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args()
    try:
        name, network = load_network(args.network)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
    result = analyze(network)
    args.out.mkdir(parents=True, exist_ok=True)
    paths = result["branch_impedances"]
    with (args.out / "impedance.csv").open("w", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(["frequency_hz", "impedance_ohm", "real_ohm", "imag_ohm", *[f"branch_{k}_ohm" for k in paths]])
        for i, (f, z) in enumerate(zip(result["frequency_hz"], result["impedance_complex"])):
            writer.writerow([f"{v:.9g}" for v in (f, abs(z), z.real, z.imag, *(abs(b[i]) for b in paths.values()))])
    report = summary(name, network, result)
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    plot(args.out / "impedance.png", name, network, result)
    print(json.dumps({k: v for k, v in report.items() if k != "network"}, indent=2))


if __name__ == "__main__":
    main()
