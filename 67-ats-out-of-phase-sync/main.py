"""ATS out-of-phase sync transfer logic - validation driver.

Compiles the unmodified C firmware template (firmware/ats.c) with the
host harness (test_host/host_main.c) using clang, runs deterministic
two-source scenarios (utility + generator sines with injected phase /
frequency / amplitude offsets), and checks: zero-crossing detection and
interpolation accuracy, per-channel frequency estimate, phase-angle
estimate, the sync interlock (ALLOW in-phase, BLOCK out-of-phase /
out-of-band / undervoltage / not-yet-synced), and break-before-make
open-transition sequencing with dead time and no contactor overlap.

    python3 main.py

The firmware is a template compiled for the host; no MCU was run, no
ATS hardware was exercised, no safety-compliance claim is made.
Deterministic: fixed scenarios, no randomness.
"""

from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRMWARE = HERE / "firmware"
HOST = HERE / "test_host"

FS = 8000.0
NOM_F = 60.0
MAX_PHASE = 15.0
DEAD = 40
N_SAMPLES = 2000          # 0.25 s
REQ_AT = 1000

# scenario name -> (f_u, f_g, phase_deg, amp_u, amp_g, request_at)
SCENARIOS = {
    "A_inphase":  (59.97, 59.97, 0.0, 1.0, 1.0, REQ_AT),
    "B_120deg":   (60.0, 60.0, 120.0, 1.0, 1.0, REQ_AT),
    "C_20deg":    (60.0, 60.0, 20.0, 1.0, 1.0, REQ_AT),
    "D_10deg":    (60.0, 60.0, 10.0, 1.0, 1.0, REQ_AT),
    "E_gen65Hz":  (60.0, 65.0, 0.0, 1.0, 1.0, REQ_AT),
    "F_lowvolt":  (60.0, 60.0, 0.0, 0.8, 1.0, REQ_AT),
    "G_early":    (60.0, 60.0, 0.0, 1.0, 1.0, 5),
    "H_30deg":    (60.0, 60.0, 30.0, 1.0, 1.0, REQ_AT),
}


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


def build_exe(workdir: Path, src_root: Path | None = None) -> Path:
    root = src_root or HERE
    fw = root / "firmware"
    host = root / "test_host"
    exe = workdir / "host_ats"
    cmd = ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
           "-I", str(fw), "-lm",
           str(fw / "ats.c"), str(host / "host_main.c"), "-o", str(exe)]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return exe


def run_scenario(exe: Path, name: str) -> dict:
    f_u, f_g, ph, au, ag, req = SCENARIOS[name]
    out = subprocess.run(
        [str(exe), str(f_u), str(f_g), str(ph), str(au), str(ag),
         str(N_SAMPLES), str(req)],
        check=True, capture_output=True, text=True).stdout
    tr = {"cfg": None, "zc_u": [], "zc_g": [], "freq_u": [], "freq_g": [],
          "amp_u": [], "phase": [], "cmd": None, "sw": [], "tick": []}
    for line in out.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "CFG":
            tr["cfg"] = tuple(float(x) for x in f[1:5])
        elif f[0] == "ZC" and f[1] == "U":
            tr["zc_u"].append(float(f[2]))
        elif f[0] == "ZC" and f[1] == "G":
            tr["zc_g"].append(float(f[2]))
        elif f[0] == "FREQ" and f[1] == "U":
            tr["freq_u"].append(float(f[2]))
        elif f[0] == "FREQ" and f[1] == "G":
            tr["freq_g"].append(float(f[2]))
        elif f[0] == "AMP" and f[1] == "U":
            tr["amp_u"].append(float(f[2]))
        elif f[0] == "PHASE":
            tr["phase"].append(float(f[1]))
        elif f[0] == "CMD":
            tr["cmd"] = (f[1], f[2], int(f[3]))
        elif f[0] == "SW":
            tr["sw"].append((f[1], int(f[2])))
        elif f[0] == "TICK":
            tr["tick"].append((int(f[1]), f[2], int(f[3]), int(f[4])))
    return tr


def expected_crossings(f: float) -> list:
    t_max = (N_SAMPLES - 1) / FS
    ks = []
    k = 1
    while k / f <= t_max + 1e-12:
        ks.append(k / f)
        k += 1
    return ks


def run_checks(make_plots=True, workdir=None, src_root=None):
    rep = Report()
    own_tmp = workdir is None
    if own_tmp:
        workdir = Path(tempfile.mkdtemp())
    exe = build_exe(workdir, src_root)
    traces = {name: run_scenario(exe, name) for name in SCENARIOS}

    print("ATS out-of-phase sync 67 - main.py (C firmware template "
          "compiled with clang host harness; no MCU, no ATS hardware)")
    print("Configuration")
    print(f"  fs = {FS:.0f} Hz, nominal {NOM_F:.0f} Hz, sync band "
          f"58-62 Hz, max |phase| = {MAX_PHASE:.0f} deg, "
          f"dead time = {DEAD} samples (5 ms)")
    print(f"  scenarios: {', '.join(SCENARIOS)}; {N_SAMPLES} samples each")
    print("  deterministic: fixed sine scenarios, no randomness")

    img_dir = HERE / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    A = traces["A_inphase"]

    # ============================================ 1 measurement chain
    rep.section("Zero-crossing detection, frequency, phase estimates")
    rep.check("G01", "CFG line: fs/nominal/max-phase/dead-time",
              A["cfg"] == (FS, NOM_F, MAX_PHASE, float(DEAD)),
              f"cfg = {A['cfg']}")
    exp = expected_crossings(59.97)
    rep.check("Z01", f"rising zero-crossings on utility: {len(exp)} "
              "expected in 0.25 s",
              len(A["zc_u"]) == len(exp),
              f"detected {len(A['zc_u'])}, expected {len(exp)}")
    err = max(abs(z - e) for z, e in zip(A["zc_u"], exp)) if A["zc_u"] else 1
    rep.check("Z02", "linear-interpolated crossing times within 0.2 "
              "sample of true",
              err < 0.2 / FS,
              f"max err {err*FS:.4f} samples")
    rep.metric("zc_err_samples", err * FS)
    fu = A["freq_u"][-1] if A["freq_u"] else 0.0
    fg = A["freq_g"][-1] if A["freq_g"] else 0.0
    rep.check("F01", "frequency estimates within 0.05 Hz of 59.97 Hz",
              abs(fu - 59.97) < 0.05 and abs(fg - 59.97) < 0.05,
              f"f_u = {fu:.4f} Hz, f_g = {fg:.4f} Hz")
    rep.metric("freq_err_Hz", abs(fu - 59.97))
    H = traces["H_30deg"]
    ph = H["phase"][-1] if H["phase"] else 0.0
    # gen leading by +30 deg crosses earlier -> (zc_g - zc_u) < 0 -> -30
    rep.check("P01", "phase estimate within 0.5 deg of -30 (gen leads "
              "+30 deg; sign convention zc_g - zc_u)",
              abs(ph + 30.0) < 0.5,
              f"est {ph:.4f} deg (injected +30 lead)")
    rep.metric("phase_err_deg", abs(ph + 30.0))
    rep.check("P02", "amplitude estimate within 1% of 1.0 pu",
              A["amp_u"] and abs(A["amp_u"][-1] - 1.0) < 0.01,
              f"amp_u = {A['amp_u'][-1]:.5f} pu" if A["amp_u"] else "none")

    # ============================================ 2 interlock decisions
    rep.section("Sync interlock decisions (open-transition requests)")
    rep.check("I01", "in-phase (0 deg) request ALLOWed",
              A["cmd"][0] == "ALLOW" and A["cmd"][1] == "OK",
              f"CMD {A['cmd']}")
    B = traces["B_120deg"]
    rep.check("I02", "120 deg out-of-phase request BLOCKed (PHASE)",
              B["cmd"][0] == "BLOCK" and B["cmd"][1] == "PHASE",
              f"CMD {B['cmd']}")
    C = traces["C_20deg"]
    D = traces["D_10deg"]
    rep.check("I03", "threshold edges: 20 deg BLOCK, 10 deg ALLOW",
              C["cmd"][0] == "BLOCK" and C["cmd"][1] == "PHASE"
              and D["cmd"][0] == "ALLOW",
              f"20deg -> {C['cmd'][:2]}, 10deg -> {D['cmd'][:2]}")
    E = traces["E_gen65Hz"]
    rep.check("I04", "generator at 65 Hz BLOCKed (FREQ)",
              E["cmd"][0] == "BLOCK" and E["cmd"][1] == "FREQ",
              f"CMD {E['cmd']}")
    F = traces["F_lowvolt"]
    rep.check("I05", "utility at 0.8 pu BLOCKed (VOLT)",
              F["cmd"][0] == "BLOCK" and F["cmd"][1] == "VOLT",
              f"CMD {F['cmd']}")
    G = traces["G_early"]
    rep.check("I06", "request before any sync BLOCKed (NO_SYNC)",
              G["cmd"][0] == "BLOCK" and G["cmd"][1] == "NO_SYNC",
              f"CMD {G['cmd']}")

    # ============================================ 3 transfer sequencing
    rep.section("Break-before-make open-transition sequencing")
    sw_seq = [s for s, _n in A["sw"]]
    rep.check("T01", "ALLOWed transfer sequence UTILITY -> OPEN -> GEN",
              sw_seq == ["OPEN", "GEN"],
              f"SW events {A['sw']}")
    overlap = [t for t in A["tick"] if t[2] == 1 and t[3] == 1]
    rep.check("T02", "utility and generator contactors never closed "
              "together",
              not overlap,
              f"overlap ticks: {len(overlap)}")
    n_open = sum(1 for t in A["tick"] if t[1] == "OPEN")
    rep.check("T03", f"dead time: OPEN state lasts >= {DEAD} samples",
              n_open >= DEAD,
              f"OPEN for {n_open} samples")
    rep.metric("dead_samples", n_open)
    after_req = [t for t in B["tick"] if t[0] >= REQ_AT]
    rep.check("T04", "BLOCKed transfer: utility stays closed, generator "
              "never closes",
              all(t[2] == 1 and t[3] == 0 for t in after_req)
              and all(s != "GEN" for s, _n in B["sw"]),
              f"{len(after_req)} ticks after request, SW {B['sw']}")

    if make_plots:
        _make_figure(img_dir, A, B)

    if own_tmp:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, A, B):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=False)
    t = [n / FS * 1e3 for n, _s, _u, _g in A["tick"][:200]]
    # rebuild the two waveforms for the plot window (scenario A)
    f_u, f_g, ph, au, ag, _r = SCENARIOS["A_inphase"]
    import numpy as np
    tt = np.arange(200) / FS
    ax1.plot(tt * 1e3, au * 325 * np.sin(2 * np.pi * f_u * tt), lw=1,
             label="utility 59.97 Hz")
    ax1.plot(tt * 1e3, ag * 325 * np.sin(2 * np.pi * f_g * tt
                                        + math.radians(ph)), lw=1,
             label="generator (in phase)")
    ax1.set_xlabel("time (ms)")
    ax1.set_ylabel("voltage (V)")
    ax1.set_title("ATS scenario A: utility vs generator (in phase)")
    ax1.legend()
    ax1.grid(alpha=0.3)

    # switch timeline for A (full run) and B (blocked)
    for tr, label, ax in ((A, "A: ALLOW -> OPEN -> GEN", ax2),):
        times = [n for n, _s, _u, _g in tr["tick"]]
        states = {"UTILITY": 0, "OPEN": 1, "GEN": 2}
        vals = [states[s] for _n, s, _u, _g in tr["tick"]]
        ax.step([n / FS for n in times], vals, where="post", lw=1.5,
                label=label)
    times_b = [n for n, _s, _u, _g in B["tick"]]
    vals_b = [{"UTILITY": 0, "OPEN": 1, "GEN": 2}[s]
              for _n, s, _u, _g in B["tick"]]
    ax2.step([n / FS for n in times_b], vals_b, where="post", lw=1.5,
             ls="--", label="B: 120 deg BLOCKED (stays UTILITY)")
    ax2.axvline(REQ_AT / FS, color="k", ls=":", lw=1, label="request")
    ax2.set_yticks([0, 1, 2])
    ax2.set_yticklabels(["UTILITY", "OPEN (dead)", "GEN"])
    ax2.set_xlabel("time (s)")
    ax2.set_title("Contactor state machine: break-before-make, no overlap")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "ats_transfer.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
