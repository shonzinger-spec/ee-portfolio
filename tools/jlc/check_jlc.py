#!/usr/bin/env python3
"""Check a board's JLCPCB assembly data against the board itself.

    python3 tools/jlc/check_jlc.py <hw/kicad dir>

Finds the single *.kicad_pcb and lcsc_parts.json in that dir and the fab dir at ../fab.
Prints one line per failure and exits 1, or prints `JLC check PASS n/n` and exits 0.
"""
import csv
import glob
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_jlc as ej  # noqa: E402

LCSC_RE = re.compile(r"^C\d{2,}$")


def _placeable(board):
    return {fp["ref"]: fp for fp in board["footprints"] if not fp["ignored"]}


def check_smd_covered(board, parts):
    """(a) every smd footprint is in parts or excluded."""
    known = set(parts["parts"]) | set(parts["excluded"])
    return [f"smd footprint {fp['ref']} ({fp['lib_id']}) is neither in parts nor excluded"
            for fp in _placeable(board).values() if fp["smd"] and fp["ref"] not in known]


def check_tht_covered(board, parts):
    """(b) every non-smd footprint (through-hole or no type) is in parts or excluded."""
    known = set(parts["parts"]) | set(parts["excluded"])
    return [f"through-hole footprint {fp['ref']} ({fp['lib_id']}) is neither in parts nor excluded"
            for fp in _placeable(board).values() if not fp["smd"] and fp["ref"] not in known]


def check_ignored(board, parts):
    """(c) board_only / exclude_from_bom / exclude_from_pos_files footprints are ignored:
    they need no entry and must not be listed in parts."""
    ignored = {fp["ref"] for fp in board["footprints"] if fp["ignored"]}
    return [f"{ref} is marked board_only/exclude_from_bom/exclude_from_pos_files but is listed in parts"
            for ref in sorted(set(parts["parts"]) & ignored, key=ej.natural_key)]


def check_designators(board, parts):
    """(d) no designator in both parts and excluded, none in the json that isn't on the board."""
    errs = [f"{ref} is in both parts and excluded"
            for ref in sorted(set(parts["parts"]) & set(parts["excluded"]), key=ej.natural_key)]
    on_board = {fp["ref"] for fp in board["footprints"]}
    for section in ("parts", "excluded"):
        for ref in sorted(parts[section], key=ej.natural_key):
            if ref not in on_board:
                errs.append(f"{ref} in {section} is not on the board")
    return errs


def check_entries(board, parts):
    """(e) lcsc format, value and footprint match the board, package token in the lib id."""
    placeable = _placeable(board)
    errs = []
    for ref in sorted(parts["parts"], key=ej.natural_key):
        e, fp = parts["parts"][ref], placeable.get(ref)
        if not LCSC_RE.match(str(e.get("lcsc", ""))):
            errs.append(f"{ref}: lcsc {e.get('lcsc')!r} does not match ^C\\d{{2,}}$")
        if fp is None:
            continue  # reported by (c)/(d)
        if e.get("value") != fp["value"]:
            errs.append(f"{ref}: value {e.get('value')!r} != board Value {fp['value']!r}")
        if e.get("footprint") != fp["lib_id"]:
            errs.append(f"{ref}: footprint {e.get('footprint')!r} != board footprint {fp['lib_id']!r}")
        tok = e.get("footprint_package_token")
        if not tok or str(tok).lower() not in fp["lib_id"].lower():
            errs.append(f"{ref}: footprint_package_token {tok!r} not found in {fp['lib_id']!r}")
    return errs


def check_fab_fresh(pcb_path, parts_path, fab_dir):
    """(f) BOM and CPL exist in the fab dir and are byte-identical to a fresh export."""
    names = ej.output_names(pcb_path)
    errs = [f"{os.path.join(fab_dir, n)} is missing" for n in names
            if not os.path.isfile(os.path.join(fab_dir, n))]
    if errs:
        return errs
    with tempfile.TemporaryDirectory() as tmp:
        try:
            ej.export(pcb_path, parts_path, tmp)
        except (ValueError, KeyError) as e:
            return [f"fresh export failed: {e}"]
        for n in names:
            with open(os.path.join(tmp, n), "rb") as a, open(os.path.join(fab_dir, n), "rb") as b:
                if a.read() != b.read():
                    errs.append(f"{n} in fab dir differs from a fresh export (rerun export_jlc.py)")
    return errs


def _csv_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))[1:]


def check_designator_sets(pcb_path, parts, fab_dir):
    """(g) CPL designators == BOM designators == parts keys, no duplicates."""
    bom_name, cpl_name = ej.output_names(pcb_path)
    bom_path, cpl_path = os.path.join(fab_dir, bom_name), os.path.join(fab_dir, cpl_name)
    if not (os.path.isfile(bom_path) and os.path.isfile(cpl_path)):
        return ["cannot compare designators: BOM/CPL csv missing in fab dir"]
    bom = [d.strip() for row in _csv_rows(bom_path) if len(row) > 1 for d in row[1].split(",") if d.strip()]
    cpl = [row[0] for row in _csv_rows(cpl_path) if row]
    errs = []
    for label, refs in (("BOM", bom), ("CPL", cpl)):
        dups = sorted({r for r in refs if refs.count(r) > 1}, key=ej.natural_key)
        if dups:
            errs.append(f"{label} has duplicate designators: {', '.join(dups)}")
    keys = set(parts["parts"])
    for label, refs in (("BOM", set(bom)), ("CPL", set(cpl))):
        if refs != keys:
            extra = sorted(refs - keys, key=ej.natural_key)
            missing = sorted(keys - refs, key=ej.natural_key)
            errs.append(f"{label} designators != parts keys (extra: {', '.join(extra) or '-'};"
                        f" missing: {', '.join(missing) or '-'})")
    return errs


def locate(kicad_dir):
    """(pcb_path, parts_path, fab_dir); raises FileNotFoundError with a clear message."""
    pcbs = sorted(glob.glob(os.path.join(kicad_dir, "*.kicad_pcb")))
    if len(pcbs) != 1:
        raise FileNotFoundError(f"expected exactly one *.kicad_pcb in {kicad_dir}, found {len(pcbs)}")
    parts_path = os.path.join(kicad_dir, "lcsc_parts.json")
    if not os.path.isfile(parts_path):
        raise FileNotFoundError(f"{parts_path} not found")
    return pcbs[0], parts_path, os.path.normpath(os.path.join(kicad_dir, "..", "fab"))


def run_checks(kicad_dir):
    """[(label, [errors])] for checks (a)..(g)."""
    pcb_path, parts_path, fab_dir = locate(kicad_dir)
    board, parts = ej.load_board(pcb_path), ej.load_parts(parts_path)
    return [
        ("a", check_smd_covered(board, parts)),
        ("b", check_tht_covered(board, parts)),
        ("c", check_ignored(board, parts)),
        ("d", check_designators(board, parts)),
        ("e", check_entries(board, parts)),
        ("f", check_fab_fresh(pcb_path, parts_path, fab_dir)),
        ("g", check_designator_sets(pcb_path, parts, fab_dir)),
    ]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: check_jlc.py <hw/kicad dir>", file=sys.stderr)
        return 2
    try:
        results = run_checks(argv[0])
    except (OSError, ValueError) as e:
        print(f"JLC check ERROR: {e}", file=sys.stderr)
        return 2
    failed = [(label, errs) for label, errs in results if errs]
    for label, errs in failed:
        for e in errs:
            print(f"FAIL ({label}) {e}")
    n = len(results)
    if failed:
        print(f"JLC check FAIL {n - len(failed)}/{n}")
        return 1
    print(f"JLC check PASS {n}/{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
