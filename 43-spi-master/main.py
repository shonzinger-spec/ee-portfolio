"""SPI master 43 - validation script (Icarus Verilog flow).

Builds rtl/spi_master.v + tb/tb_spi.v, runs 5 loopback transfers (all
four CPOL/CPHA modes plus a second prescaler, each with a different
injected loopback jitter delay) and checks: data integrity (rx == tx in
every mode under jitter), sclk idle level == CPOL, exactly 16 sclk
edges per transfer (8 clocks), transfer length ~ 16*(div+1) clk
cycles, exactly one done pulse per transfer, determinism.

    python3 main.py

Synthesizable educational RTL (Icarus-verified only; not synthesis/
timing verified, no silicon claim).  Deterministic (fixed jitter).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODES = [(0, 0), (1, 0), (0, 1), (1, 1), (0, 0)]   # cpol, cpha per transfer (t = cpha*2+cpol)
DIVS = [4, 4, 4, 4, 9]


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


def build_and_run(rtl_dir: Path, workdir: Path) -> dict:
    sim = workdir / "sim_spi"
    cmd = ["iverilog", "-g2012", "-o", str(sim),
           str(ROOT / "tb" / "tb_spi.v"), str(rtl_dir / "spi_master.v")]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"iverilog failed: {res.stderr}")
    res = subprocess.run(["vvp", str(sim)], capture_output=True, text=True,
                         timeout=120)
    res_lines, ndones = [], None
    done = False
    for line in res.stdout.splitlines():
        m = re.match(r"RES TX ([0-9a-f]+) RX ([0-9a-f]+) SRX ([0-9a-f]+) "
                     r"EDGES (\d+) CYCLES (\d+) IDLE ([01]) DIV (\d+)",
                     line.strip())
        if m:
            res_lines.append({
                "tx": int(m.group(1), 16), "rx": int(m.group(2), 16),
                "srx": int(m.group(3), 16),
                "edges": int(m.group(4)), "cycles": int(m.group(5)),
                "idle": int(m.group(6)), "div": int(m.group(7))})
            continue
        m = re.match(r"NDONES (\d+)", line.strip())
        if m:
            ndones = int(m.group(1))
        if line.strip() == "DONE":
            done = True
    if not done or len(res_lines) != 5:
        raise RuntimeError(f"bad run: {len(res_lines)} transfers, "
                           f"done={done}, out={res.stdout[:200]!r}")
    return {"res": res_lines, "ndones": ndones}


def run_checks(make_plots=True, rtl_dir=None):
    rep = Report()
    rtl_dir = Path(rtl_dir) if rtl_dir else ROOT / "rtl"
    workdir = Path(tempfile.mkdtemp(prefix="spi43_"))
    try:
        run = build_and_run(rtl_dir, workdir)

        print("SPI master 43 - main.py (iverilog flow; synthesizable RTL, "
              "Icarus-verified only)")
        print("Configuration")
        print("  5 loopback transfers: CPOL/CPHA = 00,01,10,11,00; div = "
              "4,4,4,4,9; per-transfer loopback jitter 1..40 ns; "
              "non-palindromic bytes A3 5C 96 3A C7")
        print("  deterministic: fixed jitter sequence")

        img_dir = ROOT / "docs" / "img"
        if make_plots:
            img_dir.mkdir(parents=True, exist_ok=True)

        rep.section("Data integrity under jitter, all 4 CPOL/CPHA modes")
        ok_all = all(r["rx"] == r["tx"] for r in run["res"])
        detail = " ".join(f"{r['tx']:02x}->{r['rx']:02x}" for r in run["res"])
        rep.check("G01", "master rx == tx for all 5 transfers (jittered "
                  "slave loopback)",
                  ok_all and len({r["rx"] for r in run["res"]}) == 5, detail)
        rep.check("G03", "slave srx == tx for all 5 transfers (mosi "
                  "stream MSB-first correct)",
                  all(r["srx"] == r["tx"] for r in run["res"]),
                  " ".join(f"{r['srx']:02x}" for r in run["res"]))
        idle_ok = all(r["idle"] == MODES[i][0] for i, r in enumerate(run["res"]))
        rep.check("G02", "sclk idle level == CPOL after every transfer",
                  idle_ok, " ".join(str(r["idle"]) for r in run["res"]))

        rep.section("Timing")
        edges_ok = all(r["edges"] == 16 for r in run["res"])
        rep.check("S01", "exactly 16 sclk edges (8 clocks) per transfer "
                  "while ss_n low",
                  edges_ok, " ".join(str(r["edges"]) for r in run["res"]))
        cyc_ok = all(abs(r["cycles"] - (16 * (r["div"] + 1) + 2)) <= 6
                     for r in run["res"])
        rep.check("S02", "transfer length ~ 16*(div+1)+2 clk cycles "
                  "(prescaler honored)",
                  cyc_ok, " ".join(f"{r['cycles']}/{16*(r['div']+1)+2}"
                                   for r in run["res"]))
        rep.check("S03", "exactly one done pulse per transfer (5 total)",
                  run["ndones"] == 5, f"NDONES {run['ndones']}")
        rep.metric("cycles_div4", run["res"][0]["cycles"])
        rep.metric("cycles_div9", run["res"][4]["cycles"])

        rep.section("Determinism")
        run2 = build_and_run(rtl_dir, workdir)
        rep.check("D01", "re-run bitwise identical",
                  run2["res"] == run["res"] and run2["ndones"] == run["ndones"],
                  "equal" if run2["res"] == run["res"] else "differ")

        if make_plots:
            _make_figure(img_dir, run)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ok = all(p for _c, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, run):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 3.5))
    labels = [f"mode {c}{p}\ndiv {d}" for (c, p), d in zip(MODES, DIVS)]
    ax.bar(labels, [r["cycles"] for r in run["res"]], color="#4C72B0")
    for i, r in enumerate(run["res"]):
        ax.plot(i, 16 * (r["div"] + 1) + 2, "r_", ms=14)
    ax.set_ylabel("clk cycles per transfer")
    ax.set_title("SPI transfer length vs 16*(div+1)+2 (red marks)")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(img_dir / "spi_timing.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
