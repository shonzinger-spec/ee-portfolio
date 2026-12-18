"""LFSR BIST 49 - validation script (Icarus Verilog flow).

Builds rtl/lfsr.v + tb/tb_lfsr.v with iverilog for WIDTH 16/32/64 and
checks: maximal period (16-bit full cycle = 2^16-1), output-bit balance,
8-bit histogram uniformity over the full period, golden first-64-bit
words vs an independent Python model, no zero state, seed sensitivity,
determinism.  One PASS/FAIL per check.

    python3 main.py

Synthesizable educational RTL (Icarus-verified only; not synthesis/timing
verified, not a vetted cryptographic PRNG).  Deterministic.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TAPS = {16: (15, 13, 12, 10), 32: (31, 21, 1, 0), 64: (63, 62, 60, 59)}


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


def golden_bits(width: int, seed: int, n: int) -> int:
    """First n output bits (MSB after each shift-left step) as an int,
    MSB-first - matches the testbench's GOLD word."""
    mask = (1 << width) - 1
    r = seed & mask
    out = 0
    for _ in range(n):
        fb = 0
        for t in TAPS[width]:
            fb ^= (r >> t) & 1
        r = ((r << 1) | fb) & mask
        out = (out << 1) | ((r >> (width - 1)) & 1)
    return out


def build_and_run(width: int, rtl_dir: Path, workdir: Path,
                  seed: int | None = None) -> dict:
    if seed is None:
        seed = (1 << width) - 1          # all-ones: tap-sensitive from step 1
    """iverilog + vvp one width; returns parsed metrics."""
    sim = workdir / f"sim_{width}_{seed}"
    cmd = ["iverilog", "-g2012", "-o", str(sim),
           f"-Ptb_lfsr.WIDTH={width}", f"-Ptb_lfsr.SEED={seed}",
           str(ROOT / "tb" / "tb_lfsr.v"), str(rtl_dir / "lfsr.v")]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if res.returncode != 0:
        raise RuntimeError(f"iverilog failed (w={width}): {res.stderr}")
    res = subprocess.run(["vvp", str(sim)], capture_output=True, text=True,
                         timeout=300)
    if res.returncode != 0:
        raise RuntimeError(f"vvp failed (w={width}): {res.stderr}")
    out = {}
    for line in res.stdout.splitlines():
        m = re.match(r"(PERIOD|BINMIN|BINMAX|ONES|ZERO|GOLD|DONE)(?:\s+(.*))?",
                     line.strip())
        if m:
            key, val = m.group(1), (m.group(2) or "").split()
            out[key] = val
    if "DONE" not in out:
        raise RuntimeError(f"no DONE (w={width}): {res.stdout!r}")
    return out


def run_checks(make_plots=True, rtl_dir=None):
    rep = Report()
    rtl_dir = Path(rtl_dir) if rtl_dir else ROOT / "rtl"
    workdir = Path(tempfile.mkdtemp(prefix="lfsr49_"))
    try:
        runs = {}
        for w in (16, 32, 64):
            runs[w] = build_and_run(w, rtl_dir, workdir)
        runs[("16b",)] = build_and_run(16, rtl_dir, workdir, seed=0x1234)

        print("LFSR BIST 49 - main.py (iverilog flow; synthesizable RTL, "
              "Icarus-verified only, not a vetted crypto PRNG)")
        print("Configuration")
        print("  primitive polys: 16: x^16+x^14+x^13+x^11+1; "
              "32: x^32+x^22+x^2+x+1; 64: x^64+x^63+x^61+x^60+1")
        print("  16-bit: full 2^16-1 cycle (period, balance, 8-bit "
              "histogram, golden); 32/64: 1e6 cycles (golden, balance)")
        print("  deterministic: fixed seeds, no randomness")

        img_dir = ROOT / "docs" / "img"
        if make_plots:
            img_dir.mkdir(parents=True, exist_ok=True)

        # ============================================ 1 structure/period
        rep.section("Maximal-length period and state coverage (16-bit)")
        r16 = runs[16]
        period = int(r16["PERIOD"][0])
        rep.check("G01", "16-bit LFSR period = 2^16 - 1 = 65535 "
                  "(maximal length)",
                  period == 65535, f"PERIOD {period}")
        rep.metric("period_16", period)
        bmin, bmax = int(r16["BINMIN"][0]), int(r16["BINMAX"][0])
        rep.check("G02", "8-bit histogram over full period: bin counts "
                  "255..256 (every nonzero state once)",
                  bmin == 255 and bmax == 256,
                  f"BINMIN {bmin} BINMAX {bmax}")
        zero = int(r16["ZERO"][0])
        rep.check("S03", "zero state never occurs (16-bit full cycle)",
                  zero == 0, f"ZERO {zero}")

        # ============================================ 2 statistics
        rep.section("Output-bit statistics and golden words")
        ones16 = int(r16["ONES"][0])
        rep.check("S01a", "16-bit output balance over full period: "
                  "ones = 2^15 = 32768 of 65535",
                  ones16 == 32768, f"ONES {ones16} / 65535")
        for w in (32, 64):
            rw = runs[w]
            ones = int(rw["ONES"][0])
            n = int(rw["ONES"][2])
            dev = abs(ones - n / 2)
            rep.check(f"S01b{w}", f"{w}-bit balance over 1e6 bits within "
                      f"5 sigma (2500)",
                      dev < 2500, f"ones {ones}, dev {dev}")
            rep.metric(f"ones_{w}", ones)
            rep.check(f"S03b{w}", f"{w}-bit: zero state never occurs "
                      f"in 1e6 cycles", int(rw["ZERO"][0]) == 0,
                      f"ZERO {rw['ZERO'][0]}")
        for w in (16, 32, 64):
            gold_sim = int(runs[w]["GOLD"][0], 16)
            gold_py = golden_bits(w, (1 << w) - 1, 64)
            rep.check(f"S02w{w}", f"{w}-bit first-64-bit golden word "
                      f"matches independent Python model",
                      gold_sim == gold_py,
                      f"sim {gold_sim:016x} vs py {gold_py:016x}")
        g16b = int(runs[("16b",)]["GOLD"][0], 16)
        rep.check("S04", "different seed -> different sequence "
                  "(seed 0x1234 vs all-ones)",
                  g16b != int(runs[16]["GOLD"][0], 16),
                  f"gold {g16b:016x} != {int(runs[16]['GOLD'][0],16):016x}")

        # ============================================ 3 determinism
        rep.section("Determinism")
        r32b = build_and_run(32, rtl_dir, workdir)
        rep.check("D01", "re-run of 32-bit sim bitwise identical",
                  r32b["GOLD"] == runs[32]["GOLD"]
                  and r32b["ONES"] == runs[32]["ONES"],
                  f"GOLD {r32b['GOLD'][0]}")

        if make_plots:
            _make_figure(img_dir, runs)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ok = all(p for _c, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, runs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 4))
    widths = [16, 32, 64]
    devs = []
    for w in widths:
        r = runs[w]
        if "N" in r.get("ONES", []):
            n = int(r["ONES"][2])
            devs.append(abs(int(r["ONES"][0]) - n / 2) / (n / 2) * 100)
        else:
            devs.append(0.0)
    ax.bar([str(w) for w in widths], devs, color=["#4C72B0"] * 3)
    ax.set_xlabel("LFSR width (bits)")
    ax.set_ylabel("output-bit imbalance (%)")
    ax.set_title("LFSR output balance (16-bit: full period, exact)")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(img_dir / "lfsr_balance.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
