"""Plot the islanding relay demo (island vs grid-connected) to docs/img/relay_response.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from relay.model import Config, detect_islanding, simulate_case  # noqa: E402


def main() -> None:
    raw = json.loads((ROOT / "examples" / "demo.json").read_text())
    duration = raw.pop("duration_s", 4.0)
    seed = raw.pop("seed", 176)
    separation = raw.pop("separation_s", 1.5)
    cfg = Config(**raw)
    cases = {}
    for name, island, sd in (("Island (matched load)", True, seed), ("Grid connected", False, seed + 1)):
        s = simulate_case(island, duration, cfg, sd, separation_s=separation)
        cases[name] = (s, detect_islanding(s, cfg))
    colors = {"Island (matched load)": "tab:red", "Grid connected": "tab:blue"}

    fig, ax = plt.subplots(4, 1, figsize=(10, 6), sharex=True)
    for name, (s, d) in cases.items():
        ax[0].plot(s["time_s"], s["frequency_hz"], color=colors[name], lw=0.8, label=name)
        ax[1].plot(s["time_s"], s["voltage_pu"], color=colors[name], lw=0.8, label=name)
        ax[2].plot(s["time_s"], d["response_ratio"], color=colors[name], label=name)
        ax[3].step(s["time_s"], d["trip"].astype(int), where="post", color=colors[name], label=name)
        if d["trip_time_s"] is not None:
            for a in ax:
                a.axvline(d["trip_time_s"], color=colors[name], ls=":", lw=1)
    for a in ax:
        a.axvline(separation, color="0.4", ls="-.", lw=1)
    ax[0].annotate("grid separates", (separation, 60.035), xytext=(4, 0), textcoords="offset points", fontsize=8)
    ax[0].axhline(cfg.nominal_frequency_hz, color="k", ls="--", lw=0.8)
    ax[0].set_ylabel("Frequency (Hz)")
    ax[0].set_title("Active frequency/reactive dither islanding relay: island vs grid-connected")
    ax[0].legend(ncol=2, fontsize=8, loc="upper right")
    ax[1].set_ylabel("Voltage (pu)")
    ax[2].axhline(cfg.response_ratio_trip, color="k", ls="--", lw=1, label="Trip threshold")
    ax[2].set_ylabel("Dither response ratio")
    ax[2].legend(fontsize=8, loc="upper right")
    ax[3].set_ylabel("Relay trip (0/1)")
    ax[3].set_xlabel("Time (s)")
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "relay_response.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
