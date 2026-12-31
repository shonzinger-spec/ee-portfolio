"""Run the default 24 h MPC vs conservative comparison and save docs/img/cooling_mpc.png."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cooling_mpc import compare_controllers  # noqa: E402


def main() -> None:
    mpc, base, ms, bs, _ = compare_controllers(hours=24.0, seed=7)
    col = lambda rows, k: [r[k] for r in rows]  # noqa: E731
    t = col(mpc, "time_h")

    fig, axs = plt.subplots(4, 1, figsize=(10, 9), sharex=True, constrained_layout=True)
    axs[0].plot(t, col(mpc, "it_kw"), color="#176b87", label="IT load")
    axs[0].plot(t, col(mpc, "facility_kw"), color="#a54c39", label="facility power (MPC)")
    axs[0].plot(t, col(base, "facility_kw"), color="#a54c39", ls="--", alpha=0.7, label="facility power (conservative)")
    axs[0].set_ylabel("Power (kW)")
    axs[1].plot(t, col(mpc, "pue"), color="#176b87", label="PUE (MPC)")
    axs[1].plot(t, col(base, "pue"), color="#a54c39", ls="--", label="PUE (conservative)")
    axs[1].set_ylabel("Instantaneous PUE")
    axs[2].plot(t, col(mpc, "chilled_water_setpoint_c"), color="#176b87", label="chilled-water setpoint (MPC)")
    axs[2].plot(t, col(base, "chilled_water_setpoint_c"), color="#a54c39", ls="--", label="chilled-water setpoint (conservative)")
    axs[2].plot(t, col(mpc, "ambient_c"), color="#6a8a3a", label="ambient")
    axs[2].set_ylabel("Temperature (C)")
    axs[3].plot(t, col(mpc, "max_rack_inlet_c"), color="#176b87", label="max rack inlet (MPC)")
    axs[3].plot(t, col(base, "max_rack_inlet_c"), color="#a54c39", ls="--", label="max rack inlet (conservative)")
    axs[3].axhline(ms["plant_assumptions"]["inlet_limit_c"], color="#333333", ls=":", label="inlet limit")
    axs[3].set_ylabel("Rack inlet (C)")
    axs[3].set_xlabel("Simulation time (h)")
    for ax in axs:
        ax.grid(alpha=0.25)
        ax.legend(loc="upper right", fontsize=8, ncol=2)
    fig.suptitle("Predictive data-center cooling vs conservative baseline (synthetic model, 24 h)")

    out = ROOT / "docs" / "img" / "cooling_mpc.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
