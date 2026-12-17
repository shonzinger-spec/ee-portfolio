"""Plot the DFIG vector-control demo to docs/img/dfig_response.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dfig.model import Config, simulate  # noqa: E402


def main() -> None:
    raw = json.loads((ROOT / "examples" / "demo.json").read_text())
    dt = raw.get("dt_s", Config.dt_s)
    wind = np.concatenate([np.full(round(s["duration_s"] / dt), s["wind_m_s"])
                           for s in raw.pop("wind_segments")])
    r = simulate(wind, Config(**raw))
    t = r["time_s"]

    fig, ax = plt.subplots(4, 1, figsize=(10, 6), sharex=True)
    ax[0].plot(t, wind, color="tab:green")
    ax[0].set_ylabel("Wind (m/s)")
    ax[0].set_title("DFIG stator-flux-oriented vector control: demo wind steps")
    ax[1].plot(t, np.asarray(r["p_ref_w"]) / 1e3, "--", color="k", label="P reference")
    ax[1].plot(t, np.asarray(r["p_export_w"]) / 1e3, color="tab:blue", label="P export")
    ax[1].plot(t, np.asarray(r["q_ref_var"]) / 1e3, "--", color="gray", label="Q reference")
    ax[1].plot(t, np.asarray(r["q_export_var"]) / 1e3, color="tab:orange", label="Q export")
    ax[1].set_ylabel("Power (kW / kvar)")
    ax[1].legend(ncol=4, fontsize=8, loc="best")
    ax[2].plot(t, r["ir_d_a"], color="tab:red", label="i_rd")
    ax[2].plot(t, r["ir_q_a"], color="tab:purple", label="i_rq")
    ax[2].plot(t, r["ir_d_ref_a"], "--", color="tab:red", lw=0.8, label="i_rd ref")
    ax[2].plot(t, r["ir_q_ref_a"], "--", color="tab:purple", lw=0.8, label="i_rq ref")
    ax[2].set_ylabel("Rotor current (A)")
    ax[2].legend(ncol=4, fontsize=8, loc="best")
    ax[3].plot(t, r["vr_mag_v"], color="tab:brown", label="|v_r|")
    ax2 = ax[3].twinx()
    ax2.plot(t, np.asarray(r["speed_rad_s"]), color="tab:cyan", label="Generator speed")
    ax2.set_ylabel("Speed (rad/s)")
    ax[3].set_ylabel("Rotor voltage (V)")
    ax[3].set_xlabel("Time (s)")
    h1, l1 = ax[3].get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax[3].legend(h1 + h2, l1 + l2, fontsize=8, loc="best")
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "dfig_response.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
