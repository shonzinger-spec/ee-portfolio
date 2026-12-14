"""Negative gate: main.py's checks must fail when any one safeguard breaks.

Each mutant patches exactly one safeguard - the protocol-id check, the
length-consistency check, the quantity bounds, the FC5 coil-state rule,
the exception-code table, the TID transaction pairing, the resync
acceptance rule, or the contextual FC5/FC6 direction resolution - and
re-runs the full check list.  A mutant is CAUGHT only if at least one
check FAILs; a crash is reported separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import modbus_tcp.frames as frames_mod  # noqa: E402
import modbus_tcp.monitor as monitor_mod  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield original
    finally:
        setattr(target, name, original)


def protocol_check_removed():
    """parse_frame no longer flags a non-zero protocol id: V03 fails."""
    real = frames_mod.parse_frame

    def no_proto(raw, skipped=0):
        pf = real(raw, skipped)
        if "BAD_PROTOCOL_ID" in pf.errors:
            pf.errors.remove("BAD_PROTOCOL_ID")
            pf.valid = not pf.errors
        return pf

    combo = contextlib.ExitStack()
    combo.enter_context(patched(frames_mod, "parse_frame", no_proto))
    combo.enter_context(patched(main, "parse_frame", no_proto))
    return combo


def length_check_removed():
    """parse_frame no longer compares the length field with the actual
    byte count: trailing bytes sail through and V02 fails."""
    real = frames_mod.parse_frame

    def no_len(raw, skipped=0):
        pf = real(raw, skipped)
        if "BAD_LENGTH" in pf.errors:
            pf.errors.remove("BAD_LENGTH")
            pf.valid = not pf.errors
        return pf

    combo = contextlib.ExitStack()
    combo.enter_context(patched(frames_mod, "parse_frame", no_len))
    combo.enter_context(patched(main, "parse_frame", no_len))
    return combo


def quantity_bounds_removed():
    """The per-FC count bounds widened to 1..65535: illegal quantities
    pass - V05 fails on the 126/2001/0 cases."""
    loose = dict(frames_mod._FC_RULES)
    for fc, (dl, _lo, _hi, w) in frames_mod._FC_RULES.items():
        loose[fc] = (dl, 1, 65535, w)
    return patched(frames_mod, "_FC_RULES", loose)


def fc5_coil_rule_removed():
    """FC5 accepts any coil-state word: the mutant drops the coil-state
    violation from the FC5 error list entirely (the rule's only data
    check) - V06's 0x1234 case then parses as valid."""
    real = frames_mod._check_fc_data

    def filtered(fc, data, is_response):
        errs = real(fc, data, is_response)
        if fc == 5:
            errs = [e for e in errs if e != "BAD_FC_DATA"]
        return errs

    return patched(frames_mod, "_check_fc_data", filtered)


def exception_table_emptied():
    """The exception-code table emptied: EVERY exception frame flags
    BAD_EXCEPTION, so V07's well-formed-exception clause fails."""
    return patched(frames_mod, "EXCEPTION_NAMES", {})


def tid_pairing_disabled():
    """Transaction pairing reports zero matched pairs: S01 fails against
    the truth model's pair count."""
    real = monitor_mod.monitor_stream

    def no_pairs(data):
        rep = real(data)
        rep.pairs_matched = 0
        return rep

    combo = contextlib.ExitStack()
    combo.enter_context(patched(monitor_mod, "monitor_stream", no_pairs))
    combo.enter_context(patched(main, "monitor_stream", no_pairs))
    return combo


def resync_acceptance_weakened():
    """The resync relocks onto ANY plausible length field without the
    structural acceptance rule: garbage mimicking a small length field
    swallows real frames - E03 fails (frames lost, skip count wrong)."""
    def naive_stream(data):
        frames = []
        pos = 0
        skipped = 0
        n = len(data)
        while pos < n:
            if n - pos < 8:
                skipped += n - pos
                break
            cands = int.from_bytes(data[pos + 4:pos + 6], "big") \
                if n - pos >= 6 else 0
            total = 6 + cands if cands >= 2 else 0
            if total == 0 or pos + total > n or cands < 2:
                skipped += 1
                pos += 1
                continue
            frames.append(frames_mod.parse_frame(data[pos:pos + total],
                                                 skipped=0))
            pos += total
        return frames, skipped

    combo = contextlib.ExitStack()
    combo.enter_context(patched(frames_mod, "parse_stream", naive_stream))
    combo.enter_context(patched(main, "parse_stream", naive_stream))
    return combo


def contextual_direction_removed():
    """FC5/FC6 frames always counted as requests (no open-TID echo
    resolution): every write transaction unpairs - S01's pair count
    collapses."""
    return patched(monitor_mod, "_is_request",
                   lambda pf, open_requests: pf.direction == "request")


MUTANTS = [
    ("M1", "protocol-id check removed", protocol_check_removed),
    ("M2", "length-consistency check removed", length_check_removed),
    ("M3", "quantity bounds removed", quantity_bounds_removed),
    ("M4", "FC5 coil-state rule removed", fc5_coil_rule_removed),
    ("M5", "exception-code table emptied", exception_table_emptied),
    ("M6", "TID transaction pairing disabled", tid_pairing_disabled),
    ("M7", "resync acceptance rule weakened", resync_acceptance_weakened),
    ("M8", "contextual FC5/FC6 direction removed",
     contextual_direction_removed),
]


def run_mutant(make_patch):
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results, _metrics, _ok = main.run_checks(make_plots=False)
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    return [cid for cid, ok in results if not ok], None


def main_gate():
    print("Modbus TCP frame parser 93 - negative gate (each mutant breaks "
          "one safeguard)")
    baseline, crash = run_mutant(contextlib.nullcontext)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING ' + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<52s} {'CRASHED':<11s} {crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<52s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
