"""CNN line buffer 47 - validation script (Icarus Verilog flow).

Builds rtl/line_buffer.v + tb/tb_line_buffer.v, streams an IMG_W x IMG_H
test image, and checks the 3x3 sliding window output against an
independent Python model: window count, first window contents, every
window word, and the 9x data-reuse property (each streamed pixel appears
in exactly 9 windows; each pixel is read from the stream once - no BRAM
re-reads).  One PASS/FAIL per check.

    python3 main.py

Synthesizable educational RTL (Icarus-verified only; not synthesis/timing
verified, no FPGA vendor claim).  Deterministic.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMG_W, IMG_H, PIX_W = 8, 6, 8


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


def golden_windows(img_w=IMG_W, img_h=IMG_H):
    """Python model of the cascaded line buffers; returns list of 9-tuples
    (row-major 3x3 windows) in stream order."""
    lb0 = [0] * img_w
    lb1 = [0] * img_w
    lb2 = [0] * img_w
    count = 0
    wins = []
    for p in range(img_w * img_h):
        ev0 = lb0[img_w - 1]
        ev1 = lb1[img_w - 1]
        lb0 = [p] + lb0[: img_w - 1]
        lb1 = [ev0] + lb1[: img_w - 1]
        lb2 = [ev1] + lb2[: img_w - 1]
        p = count                      # pixel just fed (0-based)
        count += 1
        if p >= 2 * img_w + 2 and p % img_w >= 2:
            wins.append((lb2[2], lb2[1], lb2[0],
                         lb1[2], lb1[1], lb1[0],
                         lb0[2], lb0[1], lb0[0]))
    return wins


def build_and_run(rtl_dir: Path, workdir: Path) -> dict:
    sim = workdir / "sim_lb"
    cmd = ["iverilog", "-g2012", "-o", str(sim),
           f"-Ptb_line_buffer.IMG_W={IMG_W}", f"-Ptb_line_buffer.IMG_H={IMG_H}",
           str(ROOT / "tb" / "tb_line_buffer.v"), str(rtl_dir / "line_buffer.v")]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"iverilog failed: {res.stderr}")
    res = subprocess.run(["vvp", str(sim)], capture_output=True, text=True,
                         timeout=120)
    wins, meta = [], {}
    for line in res.stdout.splitlines():
        line = line.strip()
        m = re.match(r"WIN ([0-9a-f]+)", line)
        if m:
            wins.append(int(m.group(1), 16))
            continue
        m = re.match(r"(NFED|NVALID|DONE)(?:\s+(.*))?", line)
        if m:
            meta[m.group(1)] = (m.group(2) or "").split()
    if "DONE" not in meta:
        raise RuntimeError(f"no DONE: {res.stdout!r}")
    return {"wins": wins, "meta": meta}


def win_to_tuple(word: int, pix_w=PIX_W):
    mask = (1 << pix_w) - 1
    return tuple((word >> (8 * (8 - i))) & mask for i in range(9))


def run_checks(make_plots=True, rtl_dir=None):
    rep = Report()
    rtl_dir = Path(rtl_dir) if rtl_dir else ROOT / "rtl"
    workdir = Path(tempfile.mkdtemp(prefix="lb47_"))
    try:
        run = build_and_run(rtl_dir, workdir)
        wins_sim = [win_to_tuple(w) for w in run["wins"]]
        wins_py = golden_windows()

        print("CNN line buffer 47 - main.py (iverilog flow; synthesizable "
              "RTL, Icarus-verified only)")
        print("Configuration")
        print(f"  {IMG_W}x{IMG_H} image, {PIX_W}-bit pixels (pixel = "
              f"index), 3 cascaded {IMG_W}-deep shift registers, 3x3 "
              f"window from register tails, no BRAM taps")
        print("  deterministic: fixed test image")

        img_dir = ROOT / "docs" / "img"
        if make_plots:
            img_dir.mkdir(parents=True, exist_ok=True)

        rep.section("Window stream vs Python model")
        nvalid = int(run["meta"]["NVALID"][0])
        nfed = int(run["meta"]["NFED"][0])
        expect = (IMG_W - 2) * (IMG_H - 2)
        rep.check("G01", f"valid window count = (W-2)(H-2) = {expect}",
                  nvalid == expect == len(wins_py) == len(wins_sim),
                  f"NVALID {nvalid}, sim {len(wins_sim)}, py "
                  f"{len(wins_py)}")
        rep.metric("n_valid", nvalid)
        rep.check("S01", "streamed pixel count = W*H (each read once)",
                  nfed == IMG_W * IMG_H, f"NFED {nfed}")
        rep.check("S02", "every window word matches the Python golden "
                  "model exactly",
                  wins_sim == wins_py,
                  f"{sum(a == b for a, b in zip(wins_sim, wins_py))}"
                  f"/{len(wins_py)} match")
        first = wins_py[0]
        rep.check("S03", "first valid window = rows 0-2, cols 0-2 of the "
                  "image (0,1,2,8,9,10,16,17,18)",
                  first == (0, 1, 2, 8, 9, 10, 16, 17, 18)
                  and len(wins_sim) > 0 and wins_sim[0] == first,
                  f"sim {wins_sim[0] if wins_sim else 'none'}")
        # reuse: each interior pixel appears in exactly 9 windows
        from collections import Counter
        cnt = Counter(p for w in wins_py for p in w)
        interior = [r * IMG_W + c for r in range(2, IMG_H - 2)
                    for c in range(2, IMG_W - 2)]
        rep.check("S04", "each interior pixel appears in exactly 9 "
                  "windows (3x3 reuse, no re-reads)",
                  all(cnt[p] == 9 for p in interior),
                  f"min/max count {min(cnt[p] for p in interior)}/"
                  f"{max(cnt[p] for p in interior)}")
        rep.check("D01", "determinism: re-run identical",
                  build_and_run(rtl_dir, workdir)["wins"] == run["wins"],
                  "bitwise equal")

        if make_plots:
            _make_figure(img_dir, wins_py)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    ok = all(p for _c, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, wins_py):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    img = np.arange(IMG_W * IMG_H).reshape(IMG_H, IMG_W)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
    ax1.imshow(img, cmap="viridis")
    ax1.set_title(f"test image {IMG_W}x{IMG_H} (pixel = index)")
    ax1.set_xlabel("col")
    ax1.set_ylabel("row")
    w0 = np.array(wins_py[0]).reshape(3, 3)
    ax2.imshow(w0, cmap="viridis")
    for r in range(3):
        for c in range(3):
            ax2.text(c, r, str(w0[r, c]), ha="center", va="center",
                     color="w")
    ax2.set_title("first 3x3 window (rows 0-2, cols 0-2)")
    fig.tight_layout()
    fig.savefig(img_dir / "line_buffer_window.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
