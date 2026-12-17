"""Run the default control-rod transient and save docs/img/control_transient.png."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reactor import ReactorConfig, simulate  # noqa: E402


def main() -> None:
    cfg = ReactorConfig()
    rows, summary = simulate(cfg, controller_enabled=True)
    hold_rows, _ = simulate(cfg, controller_enabled=False)
    t = [r["time_s"] for r in rows]
    th = [r["time_s"] for r in hold_rows]
    t_event = summary["load_rejection_time_s"]

    fig, axes = plt.subplots(4, 1, figsize=(10, 9), sharex=True, constrained_layout=True)
    axes[0].plot(t, [r["neutron_flux_pu"] for r in rows], color="#176b87", label="controlled flux")
    axes[0].plot(th, [r["neutron_flux_pu"] for r in hold_rows], color="#888", ls="-.", label="rod held")
    axes[0].plot(t, [r["target_power_pu"] for r in rows], "--", color="#b64b3b", label="target")
    axes[0].set_ylabel("Normalized flux (pu)")
    axes[1].plot(t, [r["rod_position_pu"] for r in rows], color="#7564a7", label="rod position")
    axes[1].set_ylabel("Rod position (pu)")
    axes[2].plot(t, [r["reactivity"] * 1e5 for r in rows], color="#3f7d4e", label="net reactivity")
    axes[2].set_ylabel("Reactivity (pcm)")
    axes[3].plot(t, [r["fuel_temperature_delta_k"] for r in rows], label="fuel")
    axes[3].plot(t, [r["coolant_temperature_delta_k"] for r in rows], label="coolant")
    axes[3].set_ylabel("Temperature deviation (K)")
    axes[3].set_xlabel("Time (s)")
    for ax in axes:
        ax.axvline(t_event, color="#555", ls=":", lw=1, label="target step" if ax is axes[0] else None)
        ax.grid(alpha=0.25)
        ax.legend(loc="best", fontsize=8)
    fig.suptitle("Six-group point-kinetics rod-control transient (synthetic, 1.0 to 0.8 pu target step)")

    out = ROOT / "docs" / "img" / "control_transient.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
