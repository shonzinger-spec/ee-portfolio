"""MIL-STD-1553B-style bus simulator - validation script.

BC runs a cyclic schedule over RTs (one alive flight-surface sensor RT,
one actuator RT, one dead RT for timeout injection); a BM passively logs
every word.  Checks: Manchester II roundtrip and convention, word
format/sync/odd parity, message ordering and fields, payload delivery
both directions, status word, BM passivity, timeout+retry+fault, idle
gaps.  One PASS/FAIL per check, METRIC lines, figure into docs/img/.

    python3 main.py

Simulated textbook protocol model - no avionics hardware, no
MIL-STD-1553 compliance claim.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bus1553 import (BM, BC, Bus, RT, ManchesterError, ParityError,
                     SYNC_CMD, SYNC_DATA, SyncError, check_parity,
                     decode_bits, decode_word, encode_bits, encode_word,
                     pack_cmd, parity_bit, unpack_cmd)  # noqa: E402
from bus1553 import bus as bus_mod  # noqa: E402
from bus1553 import manchester as man_mod  # noqa: E402
from bus1553 import word as word_mod  # noqa: E402

SENSORS = [0x1A2B, 0x3C4D, 0x5E6F]     # aileron/elevator/rudder payload
ACTUATOR_CMDS = [0x0A11, 0x0B22]


def build_bus():
    bus = Bus()
    bus.add_rt(RT(addr=5, alive=True, status=0x0800,
                  data={1: SENSORS, 2: []}))
    bus.add_rt(RT(addr=7, alive=True, status=0x0800, data={3: [0x7777]}))
    bus.add_rt(RT(addr=9, alive=False, data={1: [0xDEAD]}))
    return bus


SCHEDULE = [
    (5, 1, 3, 1),                    # RT->BC: read flight-surface sensors
    (5, 2, 2, 0, ACTUATOR_CMDS),     # BC->RT: write actuator commands
    (9, 1, 1, 1),                    # dead RT: timeout -> retry -> fault
    (7, 3, 1, 1),                    # RT->BC: read RT7 subaddr 3
]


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


def run_checks(make_plots=True):
    rep = Report()
    print("MIL-STD-1553B-style bus simulator 77 - main.py (simulated "
          "protocol; textbook model, no hardware, no compliance claim)")
    print("Configuration")
    print("  1 Mbps bus (1 us bit, 20 us/word), Manchester II bi-phase, "
          "odd parity, response timeout 14 us, BC retry x1 then fault")
    print(f"  RTs: RT5 alive (sensors {SENSORS}), RT7 alive, RT9 DEAD; "
          f"schedule: {len(SCHEDULE)} messages")
    print("  deterministic: fixed schedule, no randomness")

    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    # ============================================ 1 Manchester II
    rep.section("Manchester II bi-phase encoding")
    pattern = [(i * 7 + 3) % 2 for i in range(256)]
    rt = decode_bits(encode_bits(pattern))
    rep.check("M01", "encode->decode roundtrip on a 256-bit pattern",
              rt == pattern, f"{len(rt)} bits, match={rt == pattern}")
    rep.check("M02", "bit 1 = high-to-low (1,0); bit 0 = (0,1); (1,1) is "
              "a violation",
              encode_bits([1]) == [1, 0] and encode_bits([0]) == [0, 1]
              and decode_bits([1, 0]) == [1],
              f"enc(1)={encode_bits([1])}")
    try:
        decode_bits([1, 1])
        viol = False
    except ManchesterError:
        viol = True
    rep.check("M03", "invalid half-bit pair raises ManchesterError", viol,
              "raised" if viol else "not raised")

    # ============================================ 2 words: sync + parity
    rep.section("20-bit-time words: sync, fields, odd parity")
    cw = encode_word("cmd", pack_cmd(5, 1, 1, 3))
    dw = encode_word("data", [1] * 16)
    rep.check("W01", "word = 40 half-bits (20 bit-times); cmd and data "
              "sync distinct and decodable",
              len(cw) == 40 and len(dw) == 40
              and tuple(cw[:6]) == SYNC_CMD and tuple(dw[:6]) == SYNC_DATA
              and decode_word(cw)[0] == "cmd" and decode_word(dw)[0] == "data",
              f"len {len(cw)}/{len(dw)}, sync cmd={tuple(cw[:6])}")
    rep.check("W02", "odd parity: parity bit makes total ones odd; "
              "bad parity word rejected",
              parity_bit([1] * 16) == 1 and parity_bit([1] * 15 + [0]) == 0
              and check_parity([1] * 16 + [1])
              and not check_parity([1] * 16 + [0]),
              f"parity(16 ones)={parity_bit([1]*16)}")
    corrupted = list(cw)
    corrupted[16] ^= 1          # flip both half-bits of info bit 5
    corrupted[17] ^= 1
    try:
        decode_word(corrupted)
        det = False
    except ParityError:
        det = True
    bad_sync = [1, 0, 1, 0, 1, 0] + cw[6:]
    rep.check("W03", "corrupted word raises ParityError; garbage sync "
              "raises SyncError",
              det and _raises_sync(bad_sync),
              f"parity detected={det}")

    # ============================================ 3 bus run
    rep.section("BC schedule over RTs with BM logging")
    bus = build_bus()
    events = bus.bc.run_schedule(SCHEDULE)
    cmds = [e for e in events if e["ev"] == "cmd"]
    rep.check("B01", "4 messages executed in order; decoded cmd fields "
              "(addr/subaddr/count/tr) correct",
              len(cmds) == 4
              and [(c["fields"]["addr"], c["fields"]["subaddr"],
                    c["fields"]["count"], c["fields"]["tr"]) for c in cmds]
              == [(5, 1, 3, 1), (5, 2, 2, 0), (9, 1, 1, 1), (7, 3, 1, 1)],
              "; ".join(f"RT{c['addr']} sa{c['subaddr']} n{c['count']} "
                        f"tr{c['tr']}" for c in cmds))
    bc_data = [e["word"] for e in events if e["ev"] == "data"
               and e["src"] == "BC"]
    rep.check("B02", "BC->RT payload words delivered verbatim",
              bc_data == ACTUATOR_CMDS,
              f"BC data = {[hex(w) for w in bc_data]}")
    rt_data = [e["word"] for e in events if e["ev"] == "data"
               and e["src"] == "RT5"]
    rep.check("B03", "RT->BC sensor payload returned (3 words)",
              rt_data == SENSORS, f"RT5 data = {[hex(w) for w in rt_data]}")
    rep.metric("rt5_words", len(rt_data))
    status = [e for e in events if e["ev"] == "status"]
    rep.check("B04", "every answered message ends with an RT status word",
              len(status) == 3 and all(s["src"].startswith("RT")
                                       and s["word"] == 0x0800
                                       for s in status),
              f"{len(status)} status words, words="
              f"{[hex(s['word']) for s in status]}")
    rep.check("B05", "BM logged every transmitted word and never "
              "transmitted itself",
              all(src in ("BC", "RT5", "RT7") for src, _k, _b in bus.bm.log)
              and len(bus.bm.log) == len([e for e in events
                                          if e["ev"] in ("cmd", "data",
                                                         "status")]),
              f"BM log {len(bus.bm.log)} words, srcs="
              f"{sorted(set(s for s, _k, _b in bus.bm.log))}")
    to = [e for e in events if e["ev"] == "timeout"]
    fl = [e for e in events if e["ev"] == "fault"]
    rep.check("B06", "dead RT9: timeout after 14 us, one retry, then "
              "fault flag",
              len(to) == 2 and len(fl) == 1 and fl[0]["addr"] == 9
              and bus.bc.faults == [9]
              and all(t["after_half_bits"] == 28 for t in to),
              f"timeouts={len(to)} fault={fl[0]['addr'] if fl else '-'} "
              f"faults={bus.bc.faults}")
    rep.metric("timeouts", len(to))
    rep.check("B07", "idle gaps between words/messages (bus released)",
              bus.idle_events >= 2 * len(SCHEDULE),
              f"idle half-bits total = {bus.idle_events}")

    if make_plots:
        _make_figure(img_dir, bus)

    ok = all(p for _cid, p in rep.results)
    return rep.results, rep.metrics, ok


def _raises_sync(levels):
    try:
        decode_word(levels)
        return False
    except SyncError:
        return True


def _make_figure(img_dir, bus):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # rebuild first message waveform: cmd + 3 data + status
    segs = []
    segs.append(("cmd RT5 sa1 n3", encode_word("cmd", pack_cmd(5, 1, 1, 3))))
    for w in SENSORS:
        segs.append((f"data {w:#06x}", encode_word(
            "data", [int(b) for b in format(w, "016b")])))
    segs.append(("status", encode_word("cmd", [int(b) for b in
                                                format(0x0800, "016b")])))
    fig, ax = plt.subplots(figsize=(10, 3.5))
    x = 0
    for label, wave in segs:
        ax.plot(range(x, x + len(wave)), [v * 2 - 1 for v in wave],
                drawstyle="steps-post", lw=1.5)
        ax.text(x + len(wave) / 2, 1.15, label, ha="center", fontsize=8)
        x += len(wave) + 2
    ax.set_xlabel("half-bit (0.5 us)")
    ax.set_ylabel("bus level")
    ax.set_title("MIL-STD-1553B-style RT->BC message: cmd + 3 data + status "
                 "(Manchester II)")
    ax.set_ylim(-1.4, 1.5)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "bus_waveform.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
