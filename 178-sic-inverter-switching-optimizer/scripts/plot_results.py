"""Run the default gate-resistance sweep and save docs/img/gate_resistance_sweep.png."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from optimizer import Device, Inverter, Layout, sweep  # noqa: E402


def main() -> None:
    device, layout, inverter = Device(), Layout(), Inverter()
    rows, best = sweep(np.linspace(0.5, 12.0, 20), device, layout, inverter)
    rg = np.array([r["gate_resistance_ohm"] for r in rows])
    wf_row = best or min(rows, key=lambda r: r["total_loss_w"])
    wf = wf_row["_waveform"]

    fig, (ax1, ax3) = plt.subplots(1, 2, figsize=(10, 6), constrained_layout=True)
    ax1.stackplot(
        rg,
        [r["switching_loss_w"] for r in rows],
        [r["gate_drive_loss_w"] for r in rows],
        [r["conduction_loss_w"] for r in rows],
        labels=["switching", "gate drive", "conduction"],
        colors=["#165d9c", "#8fb8de", "#9aa5b1"],
    )
    ax1.set_xlabel("External gate resistance (ohm)")
    ax1.set_ylabel("Modeled loss (W)")
    ax1.grid(alpha=0.25)
    ax2 = ax1.twinx()
    ax2.plot(rg, [r["peak_vds_v"] for r in rows], "s--", color="#c65336", label="peak Vds")
    ax2.axhline(rows[0]["voltage_limit_v"], color="#c65336", linestyle=":", label="Vds limit")
    ax2.set_ylabel("Peak Vds (V)")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, fontsize=8)
    ax1.set_title("Loss breakdown and peak Vds vs gate resistance")

    t_off = np.asarray(wf["turn_off_time_s"]) * 1e9
    ax3.plot(t_off, wf["turn_off_vds_v"], color="#c65336", label="Vds")
    ax3.set_xlabel("Time since turn-off start (ns)")
    ax3.set_ylabel("Vds (V)", color="#c65336")
    ax3.grid(alpha=0.25)
    ax4 = ax3.twinx()
    ax4.plot(t_off, wf["turn_off_device_current_a"], color="#165d9c", label="device current")
    ax4.set_ylabel("Device current (A)", color="#165d9c")
    h1, l1 = ax3.get_legend_handles_labels()
    h2, l2 = ax4.get_legend_handles_labels()
    ax3.legend(h1 + h2, l1 + l2, loc="center right", fontsize=8)
    ax3.set_title(f"Turn-off transient at Rg = {wf_row['gate_resistance_ohm']:.2g} ohm")
    fig.suptitle("SiC inverter gate-resistance sweep (synthetic reduced-order model)")

    out = ROOT / "docs" / "img" / "gate_resistance_sweep.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
