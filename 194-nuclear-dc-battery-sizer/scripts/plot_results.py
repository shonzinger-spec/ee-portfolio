"""Plot the default emergency DC duty-cycle simulation to docs/img/bus_voltage_soc.png."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from battery_sizer import run_case  # noqa: E402


def main() -> None:
    rows, summary = run_case()
    t = [r["time_s"] / 3600 for r in rows]
    tr = summary["transient"]
    fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    ax[0].plot(t, [r["load_current_a"] for r in rows], color="tab:red", label="Load current")
    ax[0].set_ylabel("Current (A)")
    ax[1].plot(t, [r["bus_voltage_v"] for r in rows], lw=0.8, label="Bus voltage")
    ax[1].plot(t, [r["battery_terminal_v"] for r in rows], lw=0.8, label="Battery terminal voltage")
    ax[1].axhline(tr["minimum_system_voltage_v"], color="k", ls="--", label="Minimum system voltage")
    ax[1].set_ylabel("Voltage (V)")
    ax[2].plot(t, [r["state_of_charge"] for r in rows], color="tab:green", label="State of charge")
    ax[2].set_ylabel("SOC (fraction)")
    ax[2].set_xlabel("Time (h)")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend(loc="best", fontsize=8)
    ax[0].set_title("125 V emergency DC bus: synthetic 8 h duty cycle, selected battery")
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "bus_voltage_soc.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
