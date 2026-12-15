from __future__ import annotations

from pathlib import Path
import numpy as np

from .metrics import power_spectrum
from .pa import MemoryPolynomialPA, am_am_am_pm


def write_plots(output: Path, baseline: np.ndarray, corrected: np.ndarray,
                reference: np.ndarray, pa: MemoryPolynomialPA,
                baseline_metrics, dpd_metrics, fft_size: int, cyclic_prefix: int) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.style.use("dark_background")
    freq, baseline_psd = power_spectrum(baseline, fft_size, cyclic_prefix)
    _, corrected_psd = power_spectrum(corrected, fft_size, cyclic_prefix)
    order = np.argsort(freq)
    base_db = 10*np.log10(np.maximum(baseline_psd, 1e-20))
    corr_db = 10*np.log10(np.maximum(corrected_psd, 1e-20))
    np.savetxt(output / "validation_spectrum.csv",
               np.column_stack((freq[order], base_db[order], corr_db[order])), delimiter=",",
               header="normalized_frequency,baseline_output_db,dpd_output_db", comments="")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(freq[order], base_db[order], label="PA without DPD", alpha=.8)
    ax.plot(freq[order], corr_db[order], label="PA with DPD", alpha=.9)
    edge = 30 / fft_size
    ax.axvspan(-2*edge, -edge, color="#ffb000", alpha=.13, label="adjacent channels")
    ax.axvspan(edge, 2*edge, color="#ffb000", alpha=.13)
    ax.set(xlabel="Normalized baseband frequency (cycles/sample)", ylabel="Relative output power (dB)",
           title="Held-out OFDM validation spectrum")
    ax.grid(alpha=.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "spectrum.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5))
    labels = ("Lower adjacent", "Upper adjacent")
    x = np.arange(2)
    width = .35
    ax.bar(x-width/2, (baseline_metrics.lower_aclr_db, baseline_metrics.upper_aclr_db), width, label="Before DPD")
    ax.bar(x+width/2, (dpd_metrics.lower_aclr_db, dpd_metrics.upper_aclr_db), width, label="After DPD")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Adjacent/channel power ratio (dB; lower is better)")
    ax.set_title("Held-out ACLR, fixed adjacent-channel masks")
    ax.grid(axis="y", alpha=.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "aclr_comparison.png", dpi=160)
    plt.close(fig)

    magnitudes = np.linspace(0.0, max(float(np.max(np.abs(reference)))*1.05, .1), 256)
    output_amplitude, phase_deg = am_am_am_pm(pa, magnitudes)
    fig, left = plt.subplots(figsize=(8, 5))
    right = left.twinx()
    left.plot(magnitudes, output_amplitude, color="#55d6be", label="AM-AM")
    right.plot(magnitudes, phase_deg, color="#ff7f50", label="AM-PM")
    left.set(xlabel="Input envelope magnitude (normalized)", ylabel="Output envelope magnitude", title="Illustrative memory-polynomial PA characteristic")
    right.set_ylabel("AM-PM (degrees)")
    left.grid(alpha=.25)
    fig.tight_layout()
    fig.savefig(output / "pa_characteristics.png", dpi=160)
    plt.close(fig)
