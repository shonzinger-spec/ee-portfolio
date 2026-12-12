"""Matplotlib figures for the NIBP project (saved to docs/img, no interactive windows)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from . import monitor  # noqa: E402


def _shade_phases(ax, trace: monitor.Trace) -> None:
    """Shade inflate and hold phases so the cycle structure is visible."""
    labels = {monitor.PHASE_INFLATE: ("#f5e9d3", "inflate"),
              monitor.PHASE_HOLD: ("#e7f0e4", "hold")}
    drawn = set()
    for phase, (color, label) in labels.items():
        mask = trace.phase == phase
        if mask.any():
            ax.axvspan(float(trace.time_s[mask][0]), float(trace.time_s[mask][-1]),
                       color=color, zorder=0)
            drawn.add(label)
    if drawn:
        ax.axvline(0.0, lw=0.0)  # keep zorder of spans below the data


def cuff_trace(path: Path, trace: monitor.Trace, envelope_mmhg: np.ndarray,
               zoom_t0: float, zoom_t1: float) -> None:
    """Raw cuff pressure trace with a zoom on the oscillations and their envelope."""
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.5))
    ax = axes[0]
    ax.plot(trace.time_s, trace.pressure_mmhg, lw=0.8, label="cuff pressure (sensor)")
    _shade_phases(ax, trace)
    ax.set_ylabel("cuff pressure (mmHg)")
    ax.set_title("Simulated NIBP cycle: inflation, hold, 3 mmHg/s bleed, exhaust")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(alpha=0.3)

    ax = axes[1]
    zoom = (trace.time_s >= zoom_t0) & (trace.time_s <= zoom_t1)
    mid = float(np.median(trace.pressure_mmhg[zoom]))
    ax.plot(trace.time_s[zoom], trace.pressure_mmhg[zoom], lw=0.9, label="raw (0.1 mmHg LSB)")
    ax.plot(trace.time_s[zoom], mid + envelope_mmhg[zoom], lw=1.2, color="C3",
            label="envelope (band-pass + Hilbert)")
    ax.plot(trace.time_s[zoom], mid - envelope_mmhg[zoom], lw=1.2, color="C3")
    ax.axhline(mid, color="gray", lw=0.6, ls=":")
    ax.set_xlabel("time (s)")
    ax.set_ylabel("cuff pressure (mmHg)")
    ax.set_title(f"Micro-oscillations from {zoom_t0:g} s to {zoom_t1:g} s with the envelope")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def moa_method(path: Path, result, subject, ratios) -> None:
    """Pressure-domain envelope, its derivative, the MOA peak and the ratio crossings."""
    bin_p, bin_a = np.asarray(result.bin_pressure_mmhg), np.asarray(result.bin_envelope_mmhg)
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    ax.plot(bin_p, bin_a, lw=1.6, label="envelope A(P)")
    if bin_a.size > 5 and np.isfinite(bin_a).all():
        ax2 = ax.twinx()
        ax2.plot(bin_p, np.gradient(bin_a, bin_p), lw=0.9, color="C2", ls="--", label="dA/dP")
        ax2.axhline(0.0, color="C2", lw=0.5, ls=":")
        ax2.set_ylabel("dA/dP (1/mmHg)", color="C2")
        ax2.tick_params(axis="y", colors="C2")
    amax = float(np.nanmax(bin_a))
    for pressure, label, color in ((result.sbp_mmhg, "SBP", "C3"),
                                   (result.map_mmhg, "MAP", "C0"),
                                   (result.dbp_mmhg, "DBP", "C1")):
        if np.isfinite(pressure):
            ax.axvline(pressure, color=color, lw=1.2)
            ax.text(pressure, amax * 1.03, f"{label} {pressure:.0f}", color=color,
                    ha="center", fontsize=9)
    for pressure, label in ((subject.sbp_mmhg, "SBP"), (subject.map_mmhg, "MAP"),
                            (subject.dbp_mmhg, "DBP")):
        ax.axvline(pressure, color="gray", lw=0.8, ls=":")
        ax.text(pressure, -0.03 * amax, f"{label} true", color="gray", ha="center",
                fontsize=8, va="top")
    for ratio, name in ((ratios.ratio_sbp, "R_SBP"), (ratios.ratio_dbp, "R_DBP")):
        ax.axhline(ratio * amax, color="purple", lw=0.7, ls=":")
        ax.text(float(bin_p[-1]), ratio * amax, f" {name} {ratio:.2f}", color="purple",
                fontsize=8, va="center")
    ax.set_xlabel("cuff pressure (mmHg)")
    ax.set_ylabel("oscillation envelope (mmHg)")
    ax.set_ylim(-0.05 * amax, 1.12 * amax)
    ax.set_title(f"MOA method: peak {result.peak_pressure_mmhg:.1f} mmHg, "
                 f"MOA {result.moa_mmhg:.2f} mmHg (dotted gray = truth)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def cohort_validation(path: Path, errors_by_name: dict, reference_by_name: dict,
                      iso_limits: dict) -> None:
    """Error against the true pressure for SBP / MAP / DBP (Bland-Altman style vs truth)."""
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=True)
    for ax, name in zip(axes, ("SBP", "MAP", "DBP")):
        ref = np.asarray(reference_by_name[name], dtype=float)
        err = np.asarray(errors_by_name[name], dtype=float)
        keep = np.isfinite(err) & np.isfinite(ref)
        ax.plot(ref[keep], err[keep], ".", ms=3, alpha=0.45)
        mean = float(np.mean(err[keep]))
        sd = float(np.std(err[keep], ddof=1))
        for y, style in ((mean, "-"), (mean + 1.96 * sd, "--"), (mean - 1.96 * sd, "--")):
            ax.axhline(y, color="k", ls=style, lw=0.9)
        limit = iso_limits[name]
        ax.axhspan(-limit, limit, color="g", alpha=0.07)
        ax.set_title(f"{name}: mean {mean:+.2f}, SD {sd:.2f} mmHg (limit {limit:.0f})", fontsize=10)
        ax.set_xlabel(f"true {name} (mmHg)")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("reading - truth (mmHg)")
    fig.suptitle("Held-out synthetic cohort (ISO 81060-2 shape: mean <= 5 mmHg, SD <= 8 mmHg)",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def edge_cases(path: Path, cases: list) -> None:
    """Gallery of detectable conditions: (title, trace, vertical marks) per panel."""
    fig, axes = plt.subplots(len(cases), 1, figsize=(10, 2.4 * len(cases)))
    axes = np.atleast_1d(axes)
    for ax, (title, trace, marks) in zip(axes, cases):
        ax.plot(trace.time_s, trace.pressure_mmhg, lw=0.8)
        ax.set_title(title, fontsize=10, loc="left")
        ax.set_ylabel("mmHg")
        ax.grid(alpha=0.3)
        for t, label, color in marks:
            ax.axvline(t, color=color, lw=1.0, ls="--")
            ax.text(t, ax.get_ylim()[1], " " + label, color=color, fontsize=8, va="top")
    axes[-1].set_xlabel("time (s)")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def ratios_fit(path: Path, results: list, subjects: list, ratios) -> None:
    """Normalised envelope shapes of tuning-cohort subjects with the fitted ratios."""
    fig, ax = plt.subplots(figsize=(8.5, 5))
    plotted = 0
    for res, subj in zip(results, subjects):
        if plotted >= 6:
            break
        bin_p, bin_a = np.asarray(res.bin_pressure_mmhg), np.asarray(res.bin_envelope_mmhg)
        peak = float(np.nanmax(bin_a)) if bin_a.size else 0.0
        if not np.isfinite(peak) or peak <= 0:
            continue
        ax.plot(bin_p, bin_a / peak, lw=1.0, alpha=0.85,
                label=f"{subj.sbp_mmhg:.0f}/{subj.dbp_mmhg:.0f} mmHg")
        plotted += 1
    for ratio, name in ((ratios.ratio_sbp, "R_SBP"), (ratios.ratio_dbp, "R_DBP")):
        ax.axhline(ratio, color="purple", ls=":", lw=1.0)
        ax.text(float(ax.get_xlim()[1]), ratio, f" {name} {ratio:.2f}", color="purple",
                fontsize=9, va="center")
    ax.set_xlabel("cuff pressure (mmHg)")
    ax.set_ylabel("normalised envelope A(P) / MOA")
    ax.set_title("Tuning-cohort envelopes and the fitted characteristic ratios")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def make_all(img_dir: Path, figures: dict) -> None:
    """Write every figure; called from main.py with the data collected during the checks."""
    img_dir.mkdir(parents=True, exist_ok=True)
    cuff_trace(img_dir / "cuff_trace.png", *figures["cuff_trace"])
    moa_method(img_dir / "moa_method.png", *figures["moa_method"])
    cohort_validation(img_dir / "cohort_validation.png", *figures["cohort_validation"])
    edge_cases(img_dir / "edge_cases.png", figures["edge_cases"])
    if figures.get("ratios_fit") is not None:
        ratios_fit(img_dir / "ratios_fit.png", *figures["ratios_fit"])
