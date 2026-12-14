"""IEC 61131-3 Structured Text conveyor sorter - validation script.

Parses sorter.st with the ST interpreter, runs it cycle by cycle against
a virtual conveyor (1 ms scan, piston model with actuation delay), and
verifies the debounce filters, the gate state machines, the jam
interlock and the bin/pass counters.  One PASS/FAIL line per check,
METRIC lines for the README numbers, a timeline figure into docs/img/.

    python3 main.py

Everything is simulation: no PLC, no conveyor and no pneumatics exist,
and nothing here is a claim about a real product or certification.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sim import ConveyorSim, DT, ST_PATH  # noqa: E402
from st_runtime import ParseError, load_st, parse_st  # noqa: E402

CYCLE_MS = DT * 1000.0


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


def print_configuration():
    print("Configuration")
    print(f"  program: sorter.st ({ST_PATH.stat().st_size} B), scan cycle "
          f"{CYCLE_MS:g} ms, debounce window 50 ms, gate confirm timeout "
          f"200 ms, parked-item jam timeout 3000 ms")
    print("  virtual conveyor: 4 optical sensors, 3 pneumatic gates, "
          "piston actuation delay 10 ms; sensors/gates scripted per scenario")
    print("  deterministic: no randomness anywhere")


def _debounce_latencies():
    """Rise/fall latency of the 50 ms debounce on s1, in ms."""
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    for _ in range(3):                       # flicker must not pass
        sim.run(20, s1_raw=True)
        sim.run(20, s1_raw=False)
    out = lambda: sim.fb_state("d1")["out_bit"]  # noqa: E731
    assert not out()
    sim.set(s1_raw=True)
    rise = None
    for i in range(1, 200):
        sim.interp.run_cycle()
        sim.t += DT
        if out() and rise is None:
            rise = i * CYCLE_MS
    sim.set(s1_raw=False)
    fall = None
    for i in range(1, 200):
        sim.interp.run_cycle()
        sim.t += DT
        if not out() and fall is None:
            fall = i * CYCLE_MS
    return rise, fall


def run_checks(make_plots=True):
    rep = Report()
    print("IEC 61131-3 ST conveyor sorter 91 - main.py (virtual conveyor; "
          "simulation only, no PLC, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================== 1 program structure
    rep.section("ST program structure")
    src = ST_PATH.read_text()
    units = parse_st(src)
    progs = [u for u in units if u.kind == "program"]
    fbs = [u for u in units if u.kind == "function_block"]
    rep.check("C01", "sorter.st parses: 1 PROGRAM + 2 FUNCTION_BLOCKs",
              len(progs) == 1 and len(fbs) == 2
              and progs[0].name == "SorterMain"
              and {f.name for f in fbs} == {"DebounceFB", "GateFB"},
              f"program {progs[0].name if progs else '-'!r}, FBs "
              f"{sorted(f.name for f in fbs)}")
    rep.metric("st_units", len(units))
    interp = load_st(src, dt=DT)
    expected = {"s1_raw", "s2_raw", "s3_raw", "s4_raw", "gate_pattern",
                "jam_reset", "extend_fb1", "extend_fb2", "extend_fb3",
                "conveyor_run", "gate1_sol", "gate2_sol", "gate3_sol",
                "bin1_count", "bin2_count", "bin3_count", "pass_count",
                "jam_latched"}
    rep.check("C02", "all SCADA-facing inputs/outputs are declared",
              expected <= set(interp.globals),
              f"{len(expected & set(interp.globals))}/{len(expected)} "
              f"present")
    bad_kw = src.replace("END_PROGRAM", "END_PROGRM", 1)
    bad_lex = ("PROGRAM P\nVAR x : INT; END_VAR\nx := 1 @ ;\nEND_PROGRAM\n")
    rejected, details = [], []
    for bad in (bad_kw, bad_lex):
        try:
            parse_st(bad)
            rejected.append(False)
            details.append("accepted")
        except ParseError as exc:
            rejected.append(True)
            details.append(f"ParseError: {exc}")
    rep.check("C03", "malformed ST rejected with a line number (bad keyword "
              "and illegal character)",
              all(rejected) and all("line" in d for d in details),
              " | ".join(details))

    # ============================================== 2 debounce filters
    rep.section("Debounced optical sensors (50 ms window)")
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    for _ in range(3):
        sim.run(20, s1_raw=True)             # 20 ms flicker pulses
        sim.run(20, s1_raw=False)
    flicker_out = sim.fb_state("d1")["out_bit"]
    rep.check("D01", "3 x 20 ms flicker pulses rejected",
              flicker_out is False,
              f"d1.out_bit = {flicker_out} after flicker")
    rise_ms, fall_ms = _debounce_latencies()
    rep.check("D02", "stable 80 ms block passes, rise latency ~50 ms",
              rise_ms is not None and 45 <= rise_ms <= 55,
              f"rise after {rise_ms} ms")
    rep.metric("debounce_rise_ms", rise_ms or -1)
    rep.check("D03", "release after ~50 ms stable low, fall latency ~50 ms",
              fall_ms is not None and 45 <= fall_ms <= 55,
              f"fall after {fall_ms} ms")
    rep.metric("debounce_fall_ms", fall_ms or -1)

    # ============================================== 3 sorting gates
    rep.section("Gate state machines and divert logic")
    sim = ConveyorSim(pattern=1)             # divert next item at gate 1
    sim.run(300)
    sim.run(150, s1_raw=True)                # item parks at gate 1
    sol_on = sim.get("gate1_sol") is True
    run_during = sim.get("conveyor_run")
    sim.run(200, s1_raw=True)                # extend feedback confirms
    sim.run(100, s1_raw=True, extend_fb1=True)
    sim.run(150, s1_raw=False)               # item leaves the sensor
    sim.run(300, s1_raw=False, extend_fb1=False)   # piston retracts
    rep.check("S01", "gate 1 latches solenoid on item+divert, then retracts "
              "and counts the bin",
              sol_on and sim.get("gate1_sol") is False
              and sim.get("bin1_count") == 1
              and sim.get("jam_latched") is False and run_during is True,
              f"solenoid latched={sol_on}, bin1={sim.get('bin1_count')}, "
              f"jam={sim.get('jam_latched')}, run={run_during}")
    rep.metric("bin1_after_one_item", sim.get("bin1_count"))

    sim = ConveyorSim(pattern=2)             # bit 2 = gate 2 only
    sim.run(300)
    for _ in range(5):                       # heavy flicker at gate 2
        sim.run(30, s2_raw=True)
        sim.run(20, s2_raw=False)
    sim.run(300)
    rep.check("S02", "flicker at a diverting gate fires nothing",
              sim.get("gate2_sol") is False
              and sim.get("bin2_count") == 0
              and sim.get("jam_latched") is False,
              f"sol2={sim.get('gate2_sol')}, bin2={sim.get('bin2_count')}")

    sim = ConveyorSim(pattern=7)             # divert at all three gates
    sim.run(300)
    for sensor in ("s1_raw", "s2_raw", "s3_raw"):
        sim.run(150, **{sensor: True})
        sim.run(250, **{sensor: True})
        sim.run(250)
    rep.check("S03", "pattern 7 diverts one item per gate",
              (sim.get("bin1_count"), sim.get("bin2_count"),
               sim.get("bin3_count")) == (1, 1, 1)
              and sim.get("jam_latched") is False,
              f"bins=({sim.get('bin1_count')},{sim.get('bin2_count')},"
              f"{sim.get('bin3_count')})")

    # ============================================== 4 jam interlock
    rep.section("Jam detection and safety interlock")
    sim = ConveyorSim(pattern=1)
    sim.run(300)
    # item parks at gate 1 with the limit switch pinned LOW from the
    # start = failed feedback; measure solenoid-on -> jam latency
    t_on = None
    jam_at = None
    for i in range(600):
        sim.run(1, s1_raw=(i < 400), extend_fb1=False)
        if t_on is None and sim.get("gate1_sol"):
            t_on = sim.t
        if sim.get("jam_latched") and jam_at is None:
            jam_at = sim.t
    fault_ms = (jam_at - t_on) * 1000 if (jam_at and t_on) else -1
    rep.check("J01", "missing extend feedback latches a jam in ~200 ms and "
              "the interlock stops the belt and forces gates safe",
              sim.get("jam_latched") is True
              and sim.get("conveyor_run") is False
              and not any(sim.get(s) for s in
                          ("gate1_sol", "gate2_sol", "gate3_sol"))
              and 190 <= fault_ms <= 215,
              f"jam after {fault_ms:.0f} ms, run="
              f"{sim.get('conveyor_run')}, sols=("
              f"{sim.get('gate1_sol')},{sim.get('gate2_sol')},"
              f"{sim.get('gate3_sol')})")
    rep.metric("jam_feedback_latency_ms", fault_ms)
    sim.run(50, jam_reset=True)              # clear with the item removed
    sim.run(300, s1_raw=False, jam_reset=False)
    rep.check("J02", "jam_reset clears the latch and restarts the belt",
              sim.get("jam_latched") is False
              and sim.get("conveyor_run") is True,
              f"jam={sim.get('jam_latched')}, run="
              f"{sim.get('conveyor_run')}")

    sim = ConveyorSim(pattern=0)
    sim.run(300)
    sim.run(2900, s4_raw=True)               # item parked at the end sensor
    before = sim.get("jam_latched")
    sim.run(200, s4_raw=True)
    rep.check("J03", "parked item jams after the 3000 ms timeout, not before",
              before is False and sim.get("jam_latched") is True
              and sim.get("conveyor_run") is False,
              f"jam at 2.9 s={before}, at 3.1 s={sim.get('jam_latched')}")
    rep.metric("jam_parked_latency_ms", 3000)

    # ============================================== 5 counting
    rep.section("Bin / pass counters")
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    sim.run(100, s4_raw=True)                # one item reaches the end
    sim.run(500, s4_raw=False)
    rep.check("N01", "one end-sensor item counts exactly once",
              sim.get("pass_count") == 1,
              f"pass_count={sim.get('pass_count')} after 600 ms hold")
    for _ in range(2):
        sim.run(100, s4_raw=True)
        sim.run(200, s4_raw=False)
    rep.check("N02", "three items through the end sensor count 3",
              sim.get("pass_count") == 3,
              f"pass_count={sim.get('pass_count')}")
    rep.metric("pass_count_final", sim.get("pass_count"))

    rep.metric("scan_cycle_ms", CYCLE_MS)

    if make_plots:
        _make_figure(img_dir, src)

    ok = all(p for _cid, p in rep.results)
    if ok:
        return rep.results, rep.metrics, True
    return rep.results, rep.metrics, False


def _make_figure(img_dir, src):
    """Timeline of one divert + one jam: sensor, solenoid, feedback,
    belt and jam latch against time."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sim = ConveyorSim(pattern=1)
    sim.run(300)
    sim.run(150, s1_raw=True)
    sim.run(250, s1_raw=True)                # healthy divert (feedback ok)
    sim.run(150)
    sim.run(150, s1_raw=True, extend_fb1=False)   # failed limit switch
    for _ in range(300):
        sim.run(1, s1_raw=True, extend_fb1=False)
    sim.run(100, jam_reset=True)

    tr = sim.trace
    t = tr["t"]
    fig, axes = plt.subplots(5, 1, figsize=(11, 8), sharex=True)
    panels = [
        ("s1_raw (optical)", "s1_raw", 1),
        ("gate1_sol (solenoid)", "gate1_sol", 2),
        ("extend_fb1 (limit switch)", "extend_fb1", 3),
        ("conveyor_run (belt)", "conveyor_run", 4),
        ("jam_latched", "jam_latched", 5),
    ]
    for ax, (label, key, _) in zip(axes, panels):
        ax.step(t, tr[key], where="post", lw=1.6)
        ax.set_ylabel(label, rotation=0, ha="right", va="center")
        ax.set_yticks([0, 1])
        ax.grid(alpha=0.3, axis="x")
    axes[0].set_title("Virtual conveyor run: divert at gate 1, then a "
                      "failed limit switch latches the jam interlock")
    axes[-1].set_xlabel("time (s)")
    fig.tight_layout()
    fig.savefig(img_dir / "sorter_timeline.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
