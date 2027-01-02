"""Readers for SPICE output and writers for the reflection report."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import Waveform


def read_csv(path: Path) -> Waveform:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    try:
        return Waveform(*(np.array([float(r[k]) for r in rows]) for k in ("time_s", "voltage_v", "current_a")))
    except (KeyError, TypeError) as error:
        raise ValueError("CSV must contain full columns time_s, voltage_v and current_a") from error


def read_wrdata(path: Path) -> Waveform:
    """ngspice `wrdata` with `wr_singlescale` and `wr_vecnames`: a heading, then time, voltage and current."""
    lines = path.read_text().splitlines()
    if len(lines) < 3:
        raise ValueError("ngspice file is empty or incomplete")
    values = np.loadtxt(lines[1:], ndmin=2)
    if values.shape[1] != 3:
        raise ValueError("ngspice file must have three columns: time, voltage and current")
    return Waveform(*values.T)


def _finite(x) -> float | None:
    return float(x) if x is not None and np.isfinite(x) else None


def write_report(r: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "reflection_analysis.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["time_s", "incident_v", "reflected_v"])
        w.writerows([f"{v:.9g}" for v in row] for row in zip(r["time_s"], r["incident_v"], r["reflected_v"]))
    with (out / "frequencies.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["frequency_hz", "incident_amplitude_v", "gamma_real", "gamma_imag", "gamma_magnitude", "vswr", "load_real_ohm", "load_imag_ohm", "over_limit"])
        for k, g in enumerate(r["gamma"]):
            z = r["load_ohm"][k]
            w.writerow([f"{v:.7g}" for v in (r["frequency_hz"][k], r["incident_amplitude_v"][k], g.real, g.imag, abs(g), r["vswr"][k], z.real, z.imag)] + [int(r["over_limit"][k])])
    summary = {"claim_boundary": "One measuring point in a circuit simulation; not a measurement, a fault locator or a compliance test.",
               "reference_impedance_ohm": r["z0_ohm"], "period_s": r["period_s"], "frequencies": len(r["gamma"]), "vswr_limit": r["vswr_limit"],
               "last_frequency_within_limit_hz": r["last_within_limit_hz"], "first_frequency_over_limit_hz": r["first_over_limit_hz"],
               "largest_vswr": _finite(r["vswr"].max()), "share_of_changing_power_returned": r["returned_power_share"],
               "largest_reflected_voltage_share": r["largest_reflected_share"], "incident_wave_arrives_s": r["arrival_s"],
               "difference_between_last_two_periods": r["change_between_periods"],
               "warning": "more power comes back than is sent: check the direction of the current" if r["more_back_than_sent"] else None}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    fig, ax = plt.subplots(3, 1, figsize=(9, 8.5))
    t, f = r["time_s"] * 1e9, r["frequency_hz"] / 1e9
    ax[0].plot(t, r["incident_v"], label="going to the load")
    ax[0].plot(t, r["reflected_v"], label="coming back")
    ax[0].axvspan(t[-1] - r["period_s"] * 1e9, t[-1], color="gray", alpha=.15, label="period used below")
    ax[0].set(xlabel="Time (ns)", ylabel="Voltage (V)")
    ax[1].plot(f, np.abs(r["gamma"]), "o-", ms=4, color="tab:purple", label="reflected share of the voltage")
    limit = (r["vswr_limit"] - 1) / (r["vswr_limit"] + 1)
    ax[1].axhline(limit, color="tab:red", ls="--", label=f"limit (VSWR {r['vswr_limit']:g})")
    ax[1].set(xlabel="Frequency (GHz)", ylabel="|Γ|", ylim=(0, 1.05))
    ax[2].plot(f, r["load_ohm"].real, "o-", ms=4, label="resistance")
    ax[2].plot(f, r["load_ohm"].imag, "s-", ms=4, label="reactance")
    ax[2].set(xlabel="Frequency (GHz)", ylabel="Load (Ω)")
    for a in ax:
        a.grid(alpha=.3)
        a.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "reflection.png", dpi=150)
    plt.close(fig)
    return summary
