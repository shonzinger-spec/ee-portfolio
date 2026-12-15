"""Quadcopter ESC active-freewheeling firmware - validation driver.

Compiles the unmodified C firmware template (firmware/esc.c) with the
host harness (test_host/host_main.c) using clang, runs it, parses the
gate trace, and checks: commutation table, shoot-through freedom, dead
time on both leg edges, active freewheeling during off-cycles, PWM duty
linearity, brake mode, sector mapping, and simulated phase-current
ripple with FET freewheeling vs body-diode freewheeling.

    python3 main.py

The firmware is a template compiled for the host; no MCU was run and no
hardware claim is made.  Deterministic: fixed trace, Euler current sim.
"""

from __future__ import annotations

import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRMWARE = HERE / "firmware"
HOST = HERE / "test_host"

VBUS = 24.0          # battery pack voltage [V]
R_PHASE = 0.05       # motor phase resistance [ohm]
L_PHASE = 30e-6      # motor phase inductance [H]
R_DS_ON = 0.005      # MOSFET channel resistance [ohm]
V_DIODE = 0.7        # body-diode forward drop [V]
F_PWM = 24e3         # PWM frequency [Hz]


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


def build_and_run(workdir: Path, src_root: Path | None = None) -> str:
    root = src_root or HERE
    fw = root / "firmware"
    host = root / "test_host"
    exe = workdir / "host_esc"
    cmd = ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
           "-I", str(fw), str(fw / "esc.c"), str(host / "host_main.c"),
           "-o", str(exe)]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return subprocess.run([str(exe)], check=True, capture_output=True,
                          text=True).stdout


def parse_trace(text: str) -> dict:
    tr = {"cfg": None, "table": {}, "sector": {}, "tick": [], "duty": {},
          "brake": []}
    for line in text.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "CFG":
            tr["cfg"] = (int(f[1]), int(f[2]))
        elif f[0] == "TABLE":
            tr["table"][int(f[1])] = tuple(int(x) for x in f[2:5])
        elif f[0] == "SECTOR":
            tr["sector"][int(f[1])] = int(f[2])
        elif f[0] == "TICK":
            tr["tick"].append(dict(t=int(f[1]), step=int(f[2]),
                                   hi=tuple(int(c) for c in f[3]),
                                   lo=tuple(int(c) for c in f[4]),
                                   fw=int(f[5])))
        elif f[0] == "DUTY":
            tr["duty"][int(f[1])] = int(f[2])
        elif f[0] == "BRAKE":
            tr["brake"].append(dict(t=int(f[1]), step=int(f[2]),
                                    hi=tuple(int(c) for c in f[3]),
                                    lo=tuple(int(c) for c in f[4]),
                                    fw=int(f[5])))
    return tr


def simulate_ripple(tick_trace, use_fet_freewheel: bool):
    """Euler sim of one driven phase pair over one PWM period.

    hi on:  v = VBUS - I*(R + 2 Rds_on)
    off with FET freewheel (lo on): v = -I*(R + 2 Rds_on)   (recirculates)
    off without FET (dead time or diode): v = -(Vdiode + I*R)
    Returns (i_fet, i_diode) current lists when run both ways, or a
    single list; here we return peak-to-peak ripple for the requested mode.
    """
    ticks, dead = 100, 4
    # read config from trace length instead of hardcoding
    n = len(tick_trace)
    dt = 1.0 / (F_PWM * n)
    i = 0.0
    amps = []
    for row in tick_trace:
        hi, lo = row["hi"][0], row["lo"][0]
        if hi:
            v = VBUS - i * (R_PHASE + 2 * R_DS_ON)
        elif use_fet_freewheel and lo and row["fw"]:
            v = -i * (R_PHASE + 2 * R_DS_ON)
        else:
            v = -(V_DIODE + i * R_PHASE)
        i += (v - i * R_PHASE) / L_PHASE * dt
        amps.append(i)
    return amps


def run_checks(make_plots=True, workdir=None, src_root=None):
    rep = Report()
    print("Quadcopter ESC active freewheeling 79 - main.py (C firmware "
          "template compiled for host; no MCU, no hardware claim)")
    print("Configuration")
    print(f"  firmware: 6-step commutation, high-side PWM at {F_PWM/1e3:.0f} kHz "
          f"({100} ticks/period), dead time 4 ticks, active freewheeling on "
          f"the driven leg + held return leg")
    print(f"  plant model: Vbus = {VBUS:.0f} V, R = {R_PHASE} ohm, "
          f"L = {L_PHASE*1e6:.0f} uH, Rds_on = {R_DS_ON*1e3:.0f} mohm, "
          f"Vdiode = {V_DIODE} V")
    print("  deterministic: fixed trace + Euler sim, no randomness")

    tmp = Path(workdir) if workdir else Path(tempfile.mkdtemp())
    text = build_and_run(tmp, src_root)
    tr = parse_trace(text)
    ticks, dead = tr["cfg"]

    img_dir = HERE / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 configuration/table
    rep.section("Configuration and six-step commutation table")
    rep.check("G01", "timer config: 100 ticks/PWM period, 4 dead ticks",
              ticks == 100 and dead == 4, f"CFG {ticks} {dead}")
    table = tr["table"]
    rows_ok = (len(table) == 6
               and all(sorted(r) == [-1, 0, 1] for r in table.values())
               and len(set(table.values())) == 6)
    rep.check("C01", "table: 6 distinct steps, each one +1 / one -1 / one 0",
              rows_ok, f"{len(table)} rows, distinct={len(set(table.values()))}")
    rep.check("C07", "sector s maps to step s for s = 0..5",
              all(tr["sector"].get(s) == s for s in range(6)),
              " ".join(f"{s}->{tr['sector'].get(s)}" for s in range(6)))
    hi_seq = [next(i for i in range(3) if table[s][i] > 0) for s in range(6)]
    lo_seq = [next(i for i in range(3) if table[s][i] < 0) for s in range(6)]
    rep.check("C09", "six-step order: hi phases 0,0,1,1,2,2 and lo phases "
              "1,2,2,0,0,1 (cyclic commutation)",
              hi_seq == [0, 0, 1, 1, 2, 2] and lo_seq == [1, 2, 2, 0, 0, 1],
              f"hi={hi_seq} lo={lo_seq}")

    # ============================================ 2 shoot-through / dead time
    rep.section("Gate safety: shoot-through and dead time (RUN 50% period)")
    ticks_tr = tr["tick"]
    shoot = [(r["t"], i) for r in ticks_tr for i in range(3)
             if r["hi"][i] and r["lo"][i]]
    rep.check("C02", "no shoot-through: hi and lo of a leg never both on",
              not shoot and not any(r["hi"][i] and r["lo"][i]
                                    for r in tr["brake"] for i in range(3)),
              f"violations: {len(shoot)} in RUN, "
              f"{sum(r['hi'][i] and r['lo'][i] for r in tr['brake'] for i in range(3))} in BRAKE")

    # dead time: on every hi 1->0 edge, lo stays 0 for >= dead ticks;
    # on every lo 1->0 edge, hi stays 0 for >= dead ticks
    dt_ok = True
    gaps = []
    for leg in range(3):
        for k in range(len(ticks_tr) - 1):
            if ticks_tr[k]["hi"][leg] == 1 and ticks_tr[k + 1]["hi"][leg] == 0:
                gap = 0
                j = k + 1
                while j < len(ticks_tr) and ticks_tr[j]["lo"][leg] == 0:
                    gap += 1
                    j += 1
                gaps.append(("hi->lo", leg, ticks_tr[k]["t"], gap))
                if gap < dead:
                    dt_ok = False
            if ticks_tr[k]["lo"][leg] == 1 and ticks_tr[k + 1]["lo"][leg] == 0:
                gap = 0
                j = k + 1
                while j < len(ticks_tr) and ticks_tr[j]["hi"][leg] == 0:
                    gap += 1
                    j += 1
                gaps.append(("lo->hi", leg, ticks_tr[k]["t"], gap))
                if gap < dead:
                    dt_ok = False
    rep.check("C03", f"dead time >= {dead} ticks on BOTH edges "
              "(hi->lo and lo->hi) of every leg",
              dt_ok and bool(gaps),
              "; ".join(f"{e} leg{l} @t{t}: gap {g}" for e, l, t, g in gaps))

    # ============================================ 3 freewheeling / duty
    rep.section("Active freewheeling and PWM duty")
    period = ticks_tr[:ticks]          # first PWM period
    step = period[0]["step"]
    hi_phase = next(i for i in range(3) if table[step][i] > 0)
    lo_phase = next(i for i in range(3) if table[step][i] < 0)
    on_ticks = sum(1 for r in period if r["hi"][hi_phase])
    off = [r for r in period if not r["hi"][hi_phase]]
    fw_off = [r for r in off if r["fw"] == 1]
    lo_on_off = [r for r in off if r["lo"][hi_phase] == 1]
    rep.check("C04", "during every off-cycle tick (past dead time) the "
              "complementary low-side FET is on and freewheel flag set",
              len(fw_off) == len(off) - dead and len(lo_on_off) == len(off) - dead
              and all(r["lo"][lo_phase] == 1 for r in period),
              f"off ticks {len(off)}, fw {len(fw_off)}, lo-on {len(lo_on_off)} "
              f"(dead {dead}), return leg lo always on")
    rep.metric("fw_ticks", len(fw_off))

    duty_ok = all(abs(tr["duty"].get(p, -1) - p) <= 1
                  for p in (0, 25, 50, 75, 100))
    rep.check("C05", "high-side on-ticks track duty pct (0/25/50/75/100)",
              duty_ok,
              ", ".join(f"{p}%->{tr['duty'].get(p)}" for p in
                        (0, 25, 50, 75, 100)))
    rep.metric("on_ticks_50pct", tr["duty"].get(50, -1))

    # ============================================ 4 brake mode
    rep.section("Brake mode (active braking: all low-side FETs on)")
    brake = tr["brake"]
    b_ok = (len(brake) == ticks
            and all(all(r["hi"][i] == 0 for i in range(3))
                    and all(r["lo"][i] == 1 for i in range(3))
                    and r["fw"] == 1 for r in brake))
    rep.check("C06", "BRAKE: all high-sides off, all low-sides on, "
              "freewheel flag set, every tick",
              b_ok, f"{len(brake)} ticks, first: hi={brake[0]['hi']} "
              f"lo={brake[0]['lo']} fw={brake[0]['fw']}")

    # ============================================ 5 freewheel conduction loss
    rep.section("Freewheel conduction loss: FET channel vs body diode")
    i_fet = simulate_ripple(period, True)
    i_dio = simulate_ripple(period, False)
    pp_fet = max(i_fet) - min(i_fet)
    pp_dio = max(i_dio) - min(i_dio)
    off_idx = [k for k, r in enumerate(period) if not r["hi"][hi_phase]]
    loss_fet = sum(i_fet[k] ** 2 * R_DS_ON for k in off_idx) / len(off_idx)
    loss_dio = sum(i_fet[k] * V_DIODE for k in off_idx) / len(off_idx)
    rep.check("C08", "mean freewheel conduction loss with the FET on "
              "(I^2 Rds_on) < 30% of the body-diode loss (I Vdiode)",
              loss_fet < 0.3 * loss_dio,
              f"FET {loss_fet:.3f} W vs diode {loss_dio:.3f} W "
              f"(ratio {loss_fet/loss_dio:.3f}); ripple pp {pp_fet*1e3:.0f} mA")
    rep.metric("loss_fet_W", loss_fet)
    rep.metric("loss_diode_W", loss_dio)
    rep.metric("ripple_pp_mA", pp_fet * 1e3)

    if make_plots:
        _make_figure(img_dir, period, i_fet, i_dio, hi_phase, dead)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _make_figure(img_dir, ticks_tr, i_fet, i_dio, hi_phase, dead):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = [r["t"] for r in ticks_tr]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    ax1.step(t, [r["hi"][hi_phase] for r in ticks_tr], where="post",
             label=f"hi phase {hi_phase} (PWM)", lw=2)
    ax1.step(t, [r["lo"][hi_phase] for r in ticks_tr], where="post",
             label=f"lo phase {hi_phase} (freewheel)", lw=2)
    ax1.step(t, [r["fw"] for r in ticks_tr], where="post", label="freewheel",
             lw=1, ls="--")
    ax1.set_ylabel("gate state")
    ax1.set_title("ESC gate pattern, one 24 kHz PWM period at 50% duty "
                  f"(dead time {dead} ticks)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, [a * 1e3 for a in i_fet], label="active freewheeling (FET)",
             lw=2)
    ax2.plot(t, [a * 1e3 for a in i_dio], label="body-diode freewheeling",
             lw=1, ls="--")
    ax2.set_xlabel("timer tick")
    ax2.set_ylabel("phase current (mA)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "esc_gates_ripple.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
