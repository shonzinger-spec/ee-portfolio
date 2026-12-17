"""Capture a selection of signals using the same testbench and window as the PNG."""

import argparse
import sys
from pathlib import Path
from export import ROOT, save

sys.path.insert(0, str(ROOT / "tools"))
from vcd_plot import parse, find, segments, to_int

parser = argparse.ArgumentParser()
parser.add_argument("vcd")
parser.add_argument("-o")
parser.add_argument("-s")
parser.add_argument("--t0", type=float, default=0)
parser.add_argument("--t1", type=float)
args, _ = parser.parse_known_args()
k = Path(args.o).resolve().relative_to(ROOT).parts[0].split("-")[0]
tick, names, changes, end = parse(args.vcd)
scale = tick * 1e9
start = round(args.t0 / scale)
stop = min(end, round(args.t1 / scale)) if args.t1 else end
choices = {}
for item in args.s.split(","):
    key, _, mode = item.partition(":")
    vid, width = names[find(names, key)]
    if width > 32:
        continue
    parts = segments(changes.get(vid, []), start, stop)
    # Omit signals containing unknowns rather than mapping X/Z to zero.
    values = [
        to_int(v, width, mode == "s") if v is not None else None for _, _, v in parts
    ]
    if None in values or len(set(values)) < 2 or len(values) > 2000:
        continue
    xy = {a * scale: y for (a, b, v), y in zip(parts, values) if a < b}
    xy[stop * scale] = values[-1]
    if len(xy) >= 3:
        choices[key] = [list(xy), list(xy.values())]
assert choices, k
save(k, "Time (ns)", "code", "Signal", choices, "scripts/waveform.sh", "Signal")
