"""MIL-STD-704F-style 115 V AC variable-frequency DFT profiler - validation.

Synthesizes 360-800 Hz bus waveforms (clean, noisy with non-linear-load
harmonics, and deliberately out-of-spec), measures them with a
zero-padded Hann DFT + parabolic fundamental interpolation + Goertzel
harmonic bins, and runs the simulated limit checks.  One PASS/FAIL per
check, METRIC lines, figure into docs/img/.

    python3 main.py

Simulated monitor with a disclosed textbook-style limit table - no
aircraft power system, no MIL-STD-704F compliance claim.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from power704 import (LIMITS, clean_wave, dc_component,
                      estimate_frequency, evaluate, harmonic_amplitudes,
                      noisy_wave, spectrum, thd, vrms)  # noqa: E402

FS = 200e3          # sample rate [Hz]
N = 32768           # samples per capture (~164 ms)


class Report:
    def __init__(self):
        self.results = []
        self.metrics = {}
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} "
              f"{'PASS' if passed else 'FAIL'}")

    def metric(self, name, value):
        self.metrics[name] = float(value)
        print(f"    METRIC {name} = {value:.6g}")


def measure(x):
    f0 = estimate_frequency(x, FS)
    h = harmonic_amplitudes(x, FS, f0)
    return {"vrms": vrms(x), "freq": f0, "thd": thd(x, FS, f0),
            "dc": dc_component(x), "harmonics": h}


def run_checks(make_plots=True):
    rep = Report()
    print("MIL-STD-704F-style AC power profiler 73 - main.py (simulated "
          "bus; textbook-style limits, no compliance claim)")
    print("Configuration")
    print(f"  bus: 115 Vrms nominal, variable frequency 360-800 Hz; "
          f"fs = {FS/1e3:.0f} kHz, N = {N} samples/capture")
    print(f"  simulated limits: V {LIMITS['vrms_min']:.0f}-"
          f"{LIMITS['vrms_max']:.0f} Vrms, f {LIMITS['freq_min']:.0f}-"
          f"{LIMITS['freq_max']:.0f} Hz, THD <= {LIMITS['thd_max']*100:.1f}%, "
          f"single harmonic <= {LIMITS['single_harmonic_max']*100:.1f}%, "
          f"|DC| <= {LIMITS['dc_max']} V")
    print("  deterministic: formulaic noise/harmonics, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 DFT accuracy
    rep.section("High-resolution DFT: frequency and RMS")
    clean = clean_wave(417.0, FS, N)
    m_clean = measure(clean)
    rep.check("D01", "clean 417 Hz / 115 Vrms: freq within 0.02 Hz, "
              "Vrms within 0.1%",
              abs(m_clean["freq"] - 417.0) < 0.02
              and abs(m_clean["vrms"] - 115.0) < 0.115,
              f"f = {m_clean['freq']:.4f} Hz, Vrms = {m_clean['vrms']:.4f}")
    rep.metric("freq_err_clean_Hz", abs(m_clean["freq"] - 417.0))
    noisy = noisy_wave(417.0, FS, N, harmonics={3: 2.0, 5: 1.5},
                       with_noise=True)
    m_noisy = measure(noisy)
    rep.check("D02", "same estimate with switching noise + harmonics: "
              "freq within 0.02 Hz",
              abs(m_noisy["freq"] - 417.0) < 0.02,
              f"f = {m_noisy['freq']:.4f} Hz (err "
              f"{abs(m_noisy['freq']-417.0):.4f})")

    # ============================================ 2 harmonics / THD
    rep.section("Harmonic measurement and THD")
    inj3 = 115.0 * 0.02
    inj5 = 115.0 * 0.015
    h = m_noisy["harmonics"]
    rep.check("H01", "injected 3rd (2.0%) and 5th (1.5%) harmonics "
              "recovered within 3% relative",
              abs(h[2] - inj3) / inj3 < 0.03
              and abs(h[4] - inj5) / inj5 < 0.03,
              f"3rd {h[2]:.4f} Vrms (inj {inj3:.4f}), 5th {h[4]:.4f} "
              f"(inj {inj5:.4f})")
    thd_expect = math.sqrt(0.02 ** 2 + 0.015 ** 2)
    rep.check("H02", "THD matches analytic sqrt(2%^2+1.5%^2) within "
              "0.3% abs",
              abs(m_noisy["thd"] - thd_expect) < 0.003,
              f"THD = {m_noisy['thd']*100:.3f}% (expect "
              f"{thd_expect*100:.3f}%)")
    rep.metric("thd_noisy_pct", m_noisy["thd"] * 100)
    rep.check("H03", "clean waveform THD < 0.5%",
              m_clean["thd"] < 0.005,
              f"THD = {m_clean['thd']*100:.4f}%")

    # ============================================ 3 limit checks
    rep.section("Automated limit checks (simulated 704F-style table)")
    r_ok = evaluate(m_noisy["vrms"], m_noisy["freq"], m_noisy["thd"],
                    m_noisy["dc"], list(h))
    rep.check("L01", "in-spec noisy capture passes with zero violations",
              r_ok.ok, f"violations = {r_ok.violations or 'none'}")
    bad = noisy_wave(850.0, FS, N, vrms=120.0, dc=0.5,
                     harmonics={5: 6.0}, with_noise=True)
    m_bad = measure(bad)
    r_bad = evaluate(m_bad["vrms"], m_bad["freq"], m_bad["thd"],
                     m_bad["dc"], list(m_bad["harmonics"]))
    cats = " ".join(r_bad.violations)
    rep.check("L02", "out-of-spec capture flagged on voltage, frequency, "
              "THD and DC",
              not r_bad.ok and "voltage" in cats and "frequency" in cats
              and "THD" in cats and "DC" in cats,
              f"{len(r_bad.violations)} violations: "
              f"{r_bad.violations}")
    spike = noisy_wave(400.0, FS, N, harmonics={3: 4.0}, with_noise=False)
    m_sp = measure(spike)
    r_sp = evaluate(m_sp["vrms"], m_sp["freq"], m_sp["thd"], m_sp["dc"],
                    list(m_sp["harmonics"]))
    rep.check("L03", "single-harmonic spike (3rd at 4%, THD 4% < 5%) "
              "still flagged via the per-harmonic limit",
              not r_sp.ok and any("harmonic 3" in v for v in r_sp.violations)
              and m_sp["thd"] < 0.05,
              f"THD {m_sp['thd']*100:.2f}%, violations {r_sp.violations}")

    # ============================================ 4 frequency sweep
    rep.section("Variable-frequency sweep 360-800 Hz")
    errs = []
    for f in range(360, 801, 40):
        x = clean_wave(float(f), FS, N)
        errs.append(abs(estimate_frequency(x, FS) - f))
    rep.check("L04", "every sweep frequency estimated within 1 Hz",
              max(errs) < 1.0,
              f"max err {max(errs):.4f} Hz over {len(errs)} points "
              f"(360..800 step 40)")
    rep.metric("max_freq_err_sweep_Hz", max(errs))
    x_low = clean_wave(850.0, FS, N)
    m_low = measure(x_low)
    r_low = evaluate(m_low["vrms"], m_low["freq"], m_low["thd"],
                     m_low["dc"], list(m_low["harmonics"]))
    rep.check("L05", "850 Hz capture flagged as out of the 360-800 Hz "
              "band",
              any("frequency" in v for v in r_low.violations),
              f"f est {m_low['freq']:.2f} Hz -> {r_low.violations}")

    if make_plots:
        _make_figure(img_dir, noisy, m_noisy)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, x, m):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    freqs, mag = spectrum(x, FS)
    band = freqs <= 5000
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6))
    t = np.arange(400) / FS
    ax1.plot(t * 1e3, x[:400], lw=0.8)
    ax1.set_xlabel("time (ms)")
    ax1.set_ylabel("bus voltage (V)")
    ax1.set_title("115 Vrms bus capture with switching noise + harmonics")
    ax1.grid(alpha=0.3)
    ax2.semilogy(freqs[band], np.maximum(mag[band], 1e-6), lw=0.8)
    for k in (1, 3, 5):
        ax2.axvline(k * m["freq"], color="tab:red", ls="--", lw=0.8,
                    alpha=0.6)
    ax2.set_xlabel("frequency (Hz)")
    ax2.set_ylabel("amplitude (Vrms)")
    ax2.set_title(f"DFT spectrum (f0 = {m['freq']:.2f} Hz, "
                  f"THD = {m['thd']*100:.2f}%) - red lines = harmonics "
                  f"1/3/5 x f0")
    ax2.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "dft_spectrum.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
