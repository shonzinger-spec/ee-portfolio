"""Plot the V2G fleet schedule (demo config) to docs/img/fleet_dispatch.png.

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
from v2g.examples import synthetic_fleet, synthetic_prices  # noqa: E402
from v2g.model import Config, immediate_charge_baseline, optimize_fleet  # noqa: E402


def main() -> None:
    raw = json.loads((ROOT / "examples" / "demo.json").read_text())
    n = raw.pop("vehicle_count", 1000)
    seed = raw.pop("seed", 174)
    prices = raw.pop("prices_per_kwh", None)
    cfg = Config(**raw)
    prices = synthetic_prices() if prices is None else prices
    fleet = synthetic_fleet(n, len(prices), seed)
    opt = optimize_fleet(prices, fleet, cfg)
    if not opt["success"]:
        raise RuntimeError(f"optimization failed: {opt['message']}")
    base = immediate_charge_baseline(prices, fleet, cfg)
    t = len(prices)
    hours = np.arange(t)

    fig, ax = plt.subplots(3, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [1, 2, 1]})
    ax[0].step(hours, prices, where="mid", color="k")
    ax[0].set_ylabel("Price ($/kWh)")
    ax[0].set_title(f"{n}-vehicle fleet day-ahead V2G schedule: optimized vs earliest-charge baseline")
    ax[1].bar(hours, opt["grid_import_kw"], color="tab:blue", alpha=0.8, label="Optimized import")
    ax[1].bar(hours, -np.asarray(opt["grid_export_kw"]), color="tab:green", alpha=0.8, label="Optimized export (V2G)")
    ax[1].plot(hours, base["grid_import_kw"], "o--", color="tab:red", ms=3, label="Baseline import")
    ax[1].axhline(cfg.import_limit_kw, color="gray", ls=":", lw=1, label="Import / export limits")
    ax[1].axhline(-cfg.export_limit_kw, color="gray", ls=":", lw=1)
    ax[1].set_ylim(-1200, 3300)
    ax[1].set_ylabel("Fleet power (kW, import +)")
    ax[1].legend(ncol=2, fontsize=8, loc="upper right")
    ax[2].plot(hours, np.mean(opt["energy_kwh"][:, :t] / fleet.capacity_kwh[:, None], axis=0) * 100,
               color="tab:purple", label="Mean fleet SOC (optimized)")
    ax[2].set_ylabel("Mean SOC (%)")
    ax[2].set_xlabel("Hour of day")
    ax[2].legend(fontsize=8)
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "docs" / "img" / "fleet_dispatch.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(out)


if __name__ == "__main__":
    main()
