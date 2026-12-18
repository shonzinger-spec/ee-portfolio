"""DDS AWG 45 - validation script (Icarus Verilog flow).

Builds rtl/dds.v + tb/tb_dds.v with iverilog, runs the 4096-sample
simulation for two FTW values (FFT bins 100 and 200) plus a DC (FTW=0)
run, and checks: peak FFT bin accuracy, SFDR spectral purity, output
amplitude/mean, first-64-samples golden vs an independent Python DDS
model (within 1 LSB), DC behaviour, determinism.  One PASS/FAIL per check.

    python3 main.py

Synthesizable educational RTL (Icarus-verified only; not synthesis/timing
verified, no EDA-vendor tool claim).  Deterministic.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
PB = 12
N_SAMP = 4096
BIN1 = 100
FTW1 = BIN1 * (1 << (32 - 12))   # bin 100 of 4096  (= 100 * 2^20)
FTW2 = 2 * FTW1                   # bin 200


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


def golden_samples(ftw: int, n: int, pb=PB) -> list[int]:
    """Independent Python DDS model: 32-bit accumulator, top pb bits into a
    sine LUT of 2^pb entries, full-scale (2^(OUT_W-1))-1."""
    lut = [int(round(np.sin(2 * np.pi * i / (1 << pb)) * ((1 << 11) - 1)))
           for i in range(1 << pb)]
    acc = 0
    out = []
    for _ in range(n):
        out.append(lut[(acc >> (32 - pb)) & ((1 << pb) - 1)])
        acc = (acc + ftw) & 0xFFFFFFFF
    return out


def build_and_run(ftw: int, rtl_dir: Path, workdir: Path) -> list[int]:
    sim = workdir / f"sim_{ftw}"
    cmd = ["iverilog", "-g2012", "-o", str(sim),
           f"-Ptb_dds.FTW=32'd{ftw}",
           str(ROOT / "tb" / "tb_dds.v"), str(rtl_dir / "dds.v")]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"iverilog failed (ftw={ftw}): {res.stderr}")
    res = subprocess.run(["vvp", str(sim)], capture_output=True, text=True,
                         timeout=120)
    samps = []
    done = False
    for line in res.stdout.splitlines():
        m = re.match(r"SAMP ([0-9a-f]+)", line.strip())
        if m:
            v = int(m.group(1), 16)
            samps.append(v - 4096 if v >= 2048 else v)   # signed 12-bit
        elif line.strip() == "DONE":
            done = True
    if not done or len(samps) != N_SAMP:
        raise RuntimeError(f"bad run (ftw={ftw}): {len(samps)} samples, "
                           f"done={done}")
    return samps


def fft_peak_bin(samps) -> int:
    spec = np.abs(np.fft.rfft(np.asarray(samps, float))) * 2 / len(samps)
    return int(np.argmax(spec)), spec


def sfdr_db(spec, peak_bin) -> float:
    mask = np.ones(len(spec), bool)
    for k in (peak_bin - 1, peak_bin, peak_bin + 1):
        if 0 <= k < len(spec):
            mask[k] = False
    spur = spec[mask].max()
    return 20 * np.log10(spec[peak_bin] / spur) if spur > 0 else 999.0


def run_checks(make_plots=True, rtl_dir=None):
    rep = Report()
    rtl_dir = Path(rtl_dir) if rtl_dir else ROOT / "rtl"
    workdir = Path(tempfile.mkdtemp(prefix="dds45_"))
    try:
        s1 = build_and_run(FTW1, rtl_dir, workdir)
        s2 = build_and_run(FTW2, rtl_dir, workdir)
        s0 = build_and_run(0, rtl_dir, workdir)

        print("DDS AWG 45 - main.py (iverilog flow; synthesizable RTL, "
              "Icarus-verified only)")
        print("Configuration")
        print(f"  32-bit phase accumulator + FTW, top {PB} bits -> sine ROM "
              f"(2^{PB} x 12-bit), signed 12-bit output")
        print(f"  runs: 4096 samples at FTW=bin {BIN1}, bin {2*BIN1}, FTW=0 "
              f"(DC); deterministic")

        img_dir = ROOT / "docs" / "img"
        if make_plots:
            img_dir.mkdir(parents=True, exist_ok=True)

        rep.section("Frequency accuracy and spectral purity")
        k1, spec1 = fft_peak_bin(s1)
        rep.check("G01", f"FTW=bin {BIN1} -> FFT peak at bin {BIN1} of "
                  f"{N_SAMP}",
                  k1 == BIN1, f"peak bin {k1}")
        k2, _ = fft_peak_bin(s2)
        rep.check("G02", f"doubling FTW -> peak bin {2*BIN1}",
                  k2 == 2 * BIN1, f"peak bin {k2}")
        sfdr = sfdr_db(spec1, k1)
        rep.check("S01", "SFDR >= 80 dB (spectral purity, 4096-pt FFT)",
                  sfdr >= 80, f"SFDR {sfdr:.1f} dB")
        rep.metric("sfdr_db", sfdr)

        rep.section("Amplitude, DC offset, golden model")
        peak = int(np.abs(s1).max())
        rep.check("S02", "peak amplitude = full-scale LUT max 2047 "
                  "(within rounding)",
                  2040 <= peak <= 2047, f"peak {peak}")
        mean = float(np.mean(s1))
        rep.check("S03", "mean output ~ 0 (no DC offset)",
                  abs(mean) < 5, f"mean {mean:.3f}")
        gold = golden_samples(FTW1, 64)
        dev = max(abs(a - b) for a, b in zip(s1[:64], gold))
        rep.check("S04", "first 64 samples match independent Python DDS "
                  "model within 1 LSB",
                  dev <= 1, f"max dev {dev} LSB")
        rep.check("S05", "FTW=0 -> constant DC output = ROM[0] = 0",
                  all(v == 0 for v in s0), f"all zero: "
                  f"{all(v == 0 for v in s0)}")

        rep.section("Determinism")
        s1b = build_and_run(FTW1, rtl_dir, workdir)
        rep.check("D01", "re-run bitwise identical", s1b == s1,
                  "equal" if s1b == s1 else "differ")

        if make_plots:
            _make_figure(img_dir, s1, spec1, k1)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ok = all(p for _c, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, samps, spec, peak_bin):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    t = np.arange(len(samps))
    ax1.plot(t[:256], samps[:256], lw=0.8)
    ax1.set_title("output waveform (first 256 samples, FTW = bin 100)")
    ax1.set_xlabel("sample")
    ax1.set_ylabel("amplitude (LSB)")
    ax1.grid(alpha=0.3)
    ax2.semilogy(np.arange(len(spec)), spec + 1e-12)
    ax2.axvline(peak_bin, color="r", ls="--", lw=0.8)
    ax2.set_title(f"4096-pt FFT magnitude (peak bin {peak_bin})")
    ax2.set_xlabel("bin")
    ax2.set_ylabel("magnitude")
    ax2.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(img_dir / "dds_spectrum.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
