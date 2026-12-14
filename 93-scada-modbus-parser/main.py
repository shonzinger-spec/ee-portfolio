"""Modbus TCP frame parser - validation script.

Generates a deterministic PLC capture (valid traffic + seeded content
faults + garbage + a truncated tail), runs the parser and monitor over
it, and verifies every frame's verdict against the generator's truth.
One PASS/FAIL line per check, METRIC lines for the README numbers,
figures into docs/img/.

    python3 main.py

Everything is simulation: no PLC, network or SCADA server exists, and
nothing here is a claim about a real product or certification.
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from modbus_tcp import (  # noqa: E402
    ERROR_NAMES,
    EXCEPTION_NAMES,
    FUNCTION_NAMES,
    TrafficConfig,
    generate_traffic,
    hex_to_bytes,
    monitor_stream,
    parse_frame,
    parse_stream,
)

CFG = TrafficConfig()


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
    print(f"  capture: {CFG.n_transactions} transactions x 2 frames (+ "
          f"exceptions), corruption {CFG.corrupt_frac * 100:.0f}% of frames "
          f"(content faults only), garbage {CFG.garbage_frac * 100:.0f}% "
          f"of frame slots, truncated tail {CFG.tail_truncate_bytes} B")
    print(f"  function codes: {', '.join(str(f) for f in sorted(FUNCTION_NAMES))}")
    print(f"  bounds: FC1/2 coils <= 2000, FC3/4 registers <= 125, "
          f"FC16 registers <= 123, FC5 coil states 0x0000/0xFF00")
    print("  seeds: traffic 9300 only; every frame and verdict deterministic")


def run_checks(make_plots=True):
    rep = Report()
    print("Modbus TCP frame parser 93 - main.py (synthetic SCADA traffic; "
          "simulation only, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    tr = generate_traffic(CFG)
    mon = monitor_stream(tr.stream)
    agreement = _frame_agreement(tr)
    truth = tr.truth

    # ================================================== 1 stream parsing
    rep.section("Stream parsing against generator truth")
    rep.check("V01", "every generated frame found and verdict-matched",
              mon.n_frames == truth["n_frames"] and agreement == truth["n_frames"],
              f"{agreement}/{truth['n_frames']} frame verdicts match "
              f"(parser found {mon.n_frames})")
    rep.metric("frames_generated", truth["n_frames"])
    rep.metric("frames_parsed", mon.n_frames)
    rep.metric("frame_verdict_agreement", agreement)
    rep.metric("frames_valid", mon.n_valid)
    rep.metric("frames_invalid", mon.n_invalid)

    rep.check("S01", "monitor statistics match the truth model",
              mon.error_counts == _label_errors(truth)
              and mon.fc_counts == truth["fc_counts"]
              and mon.pairs_matched == truth["pairs"]
              and mon.exceptions == truth["exceptions"]
              and mon.skipped_bytes == truth["garbage_bytes"],
              f"errors {mon.error_summary()}; pairs {mon.pairs_matched}/"
              f"{truth['pairs']}; exc {mon.exceptions}/{truth['exceptions']}; "
              f"skipped {mon.skipped_bytes}/{truth['garbage_bytes']}")
    rep.metric("pairs_matched", mon.pairs_matched)
    rep.metric("exceptions_parsed", mon.exceptions)
    rep.metric("garbage_skipped_bytes", mon.skipped_bytes)
    for fc, n in sorted(mon.fc_counts.items()):
        rep.metric(f"fc_{fc}_count", n)

    # ================================================== 2 isolated faults
    rep.section("Isolated structural faults (single-frame streams)")
    # V02: corrupted length field, isolated so no stream desync can cascade
    good = tr.frames[0]
    bad_len = bytearray(good)
    ln = int.from_bytes(bad_len[4:6], "big") - 2   # shrink: trailing bytes
    bad_len[4:6] = ln.to_bytes(2, "big")
    pf = parse_frame(bytes(bad_len))
    rep.check("V02", "corrupted length field flagged BAD_LENGTH",
              not pf.valid and "BAD_LENGTH" in pf.errors,
              f"length {pf.length_field} vs {len(good)} B frame: "
              f"errors [{pf.error_summary()}]")
    # V03: corrupted protocol id
    bad_proto = bytearray(good)
    bad_proto[2], bad_proto[3] = 0x12, 0x34
    pf = parse_frame(bytes(bad_proto))
    rep.check("V03", "protocol id != 0 flagged BAD_PROTOCOL_ID",
              not pf.valid and "BAD_PROTOCOL_ID" in pf.errors,
              f"protocol id {pf.protocol_id}, errors [{pf.error_summary()}]")
    # a corrupted length inside a stream desyncs it - the parser recovers
    # the trailing frames by resynchronisation (the exact byte counts
    # depend on the fault; the invariant is the recovery itself)
    resync_stream = bytes(bad_len) + tr.frames[1] + tr.frames[2]
    frames2, skipped2 = parse_stream(resync_stream)
    rep.check("V04", "stream resync after a desyncing length fault",
              len(frames2) >= 2 and skipped2 >= 1,
              f"recovered {len(frames2)} frames, resync skipped {skipped2} B "
              f"around the corrupt frame")

    # ================================================== 3 per-FC bounds
    rep.section("Per-function-code bounds")
    def fc3_req(qty):
        return (1).to_bytes(2, "big") + (0).to_bytes(2, "big") \
            + (6).to_bytes(2, "big") + (1).to_bytes(1, "big") \
            + bytes([3]) + (0).to_bytes(2, "big") + qty.to_bytes(2, "big")
    ok125 = parse_frame(fc3_req(125))
    bad126 = parse_frame(fc3_req(126))
    bad0 = parse_frame(fc3_req(0))
    def fc1_req(qty):
        return (1).to_bytes(2, "big") + (0).to_bytes(2, "big") \
            + (6).to_bytes(2, "big") + (1).to_bytes(1, "big") \
            + bytes([1]) + (0).to_bytes(2, "big") + qty.to_bytes(2, "big")
    ok2000 = parse_frame(fc1_req(2000))
    bad2001 = parse_frame(fc1_req(2001))
    rep.check("V05", "register/coil count bounds enforced per FC",
              ok125.valid and not bad126.valid and not bad0.valid
              and ok2000.valid and not bad2001.valid,
              f"FC3 125 ok / 126 flagged / 0 flagged; FC1 2000 ok / "
              f"2001 flagged")
    # FC5 coil states
    def fc5(val):
        return (2).to_bytes(2, "big") + (0).to_bytes(2, "big") \
            + (6).to_bytes(2, "big") + (1).to_bytes(1, "big") \
            + bytes([5]) + (6).to_bytes(2, "big") + val.to_bytes(2, "big")
    ok_ff00 = parse_frame(fc5(0xFF00))
    bad_1234 = parse_frame(fc5(0x1234))
    rep.check("V06", "FC5 coil states restricted to 0x0000/0xFF00",
              ok_ff00.valid and not bad_1234.valid,
              f"0xFF00 ok; 0x1234 -> [{bad_1234.error_summary()}]")

    # ================================================== 4 exceptions
    rep.section("Exception frames")
    def exc(fc, code):
        # exception PDU = 2 bytes (fc|0x80, code): MBAP length = 1 unit + 2
        return (3).to_bytes(2, "big") + (0).to_bytes(2, "big") \
            + (3).to_bytes(2, "big") + (1).to_bytes(1, "big") \
            + bytes([fc | 0x80, code])
    good_exc = parse_frame(exc(3, 2))
    bad_exc = parse_frame(exc(3, 0x7F))
    rep.check("V07", "exception frames parsed with named codes",
              good_exc.is_exception and good_exc.exception_code == 2
              and good_exc.valid and not bad_exc.valid
              and "BAD_EXCEPTION" in bad_exc.errors,
              f"FC3 exc code 2 '{EXCEPTION_NAMES[2]}' ok; code 0x7F -> "
              f"BAD_EXCEPTION")
    rep.metric("exception_codes_known", len(ERROR_NAMES))

    # ================================================== 5 stream edges
    rep.section("Stream edge cases")
    # E01: truncated frame
    trunc = tr.frames[10][:6]
    pf_t = parse_frame(trunc)
    frames_t, skipped_t = parse_stream(trunc)
    rep.check("E01", "truncated frame flagged, tail bytes counted",
              not pf_t.valid and "TRUNCATED" in pf_t.errors
              and frames_t == [] and skipped_t == len(trunc),
              f"parse_frame -> TRUNCATED; stream: 0 frames, "
              f"{skipped_t} B counted (of {len(trunc)})")
    # E02: whitespace in the hex stream
    hexed = " ".join(f"{b:02x}" for b in tr.stream[:400]) + "\n"
    frames_ws, _sk = parse_stream(hex_to_bytes(hexed))
    frames_raw, _sk2 = parse_stream(tr.stream[:400])
    same = len(frames_ws) == len(frames_raw) and all(
        a.raw == b.raw for a, b in zip(frames_ws, frames_raw))
    rep.check("E02", "hex stream with whitespace/newlines identical",
              same and len(frames_ws) > 0,
              f"{len(frames_ws)} frames from the formatted hex, byte-identical")
    # E03: resync across a foreign-protocol fragment: its bytes mimic a
    # plausible MBAP length (0x0004) but carry protocol id 0x1234 - the
    # structural acceptance rule must reject the mimicking candidate and
    # relock on the real frames behind it
    gar = b"\x00\x00\x12\x34\x00\x04"
    frames_g, skipped_g = parse_stream(gar + tr.frames[0] + tr.frames[1])
    rep.check("E03", "resync rejects a mimicking fragment, relocks on MBAP",
              len(frames_g) == 2 and skipped_g == len(gar),
              f"{len(gar)} fragment bytes -> skipped {skipped_g}, "
              f"frames {len(frames_g)}")
    # E04: empty stream
    frames_e, skipped_e = parse_stream(b"")
    rep.check("E04", "empty stream parses to nothing",
              frames_e == [] and skipped_e == 0, "0 frames, 0 skipped")
    rep.metric("resync_test_skipped", skipped_g)

    # ================================================== figures
    if make_plots:
        _make_figures(img_dir, tr, mon)

    failed = [cid for cid, ok in rep.results if not ok]
    print(f"\n{len(rep.results) - len(failed)}/{len(rep.results)} checks passed")
    if failed:
        print("FAILING: " + ", ".join(failed))
        return rep.results, rep.metrics, False
    return rep.results, rep.metrics, True


def _frame_agreement(tr):
    """Frames whose parser verdict matches the generator's truth label."""
    agreement = 0
    for raw, label in zip(tr.frames, tr.labels):
        pf = parse_frame(raw)
        got = pf.error_summary() if not pf.valid else (
            "ok_exception" if pf.is_exception else "valid")
        want = label if label != "valid_exception" else "ok_exception"
        agreement += 1 if got == want else 0
    return agreement


def _label_errors(truth):
    errs = {}
    for lb in truth["labels"]:
        if lb not in ("valid", "valid_exception"):
            errs[lb] = errs.get(lb, 0) + 1
    return errs


def _make_figures(img_dir, tr, mon):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1: traffic timeline with verdicts
    fig, ax = plt.subplots(figsize=(11, 4.2))
    kinds = {"valid": 0, "ok_exception": 1}
    for i, (raw, label) in enumerate(zip(tr.frames, tr.labels)):
        y = kinds.get(label, 2 if label != "valid_exception" else 1)
        color = "tab:green" if y == 0 else ("tab:blue" if y == 1 else "tab:red")
        ax.plot(i, y, "o", color=color, ms=4)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["valid", "exception", "fault"])
    ax.set_xlabel("frame index")
    ax.set_title(f"Capture timeline: {tr.truth['n_frames']} frames, "
                 f"{tr.truth['n_corrupt']} injected content faults")
    ax.grid(alpha=0.3, axis="x")
    fig.tight_layout()
    fig.savefig(img_dir / "traffic_timeline.png", dpi=130)
    plt.close(fig)

    # 2: error categories
    fig, ax = plt.subplots(figsize=(9, 4))
    errs = _label_errors(tr.truth)
    names = [ERROR_NAMES.get(k, k) for k in errs]
    ax.barh(names, list(errs.values()), color="tab:red", alpha=0.7)
    ax.set_xlabel("frames")
    ax.set_title("Injected fault categories (all flagged by the parser)")
    ax.grid(alpha=0.3, axis="x")
    fig.tight_layout()
    fig.savefig(img_dir / "error_categories.png", dpi=130)
    plt.close(fig)

    # 3: function-code distribution
    fig, ax = plt.subplots(figsize=(9, 4))
    fcs = sorted(mon.fc_counts)
    labels = [f"FC{fc}\n{FUNCTION_NAMES.get(fc, '?')}" for fc in fcs]
    ax.bar(labels, [mon.fc_counts[fc] for fc in fcs], color="tab:blue",
           alpha=0.8)
    ax.set_ylabel("frames")
    ax.set_title("Function-code distribution over the capture")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(img_dir / "fc_distribution.png", dpi=130)
    plt.close(fig)


def main():
    _, _, ok = run_checks(make_plots=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
