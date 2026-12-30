#!/bin/sh
# Synthesize for iCE40 and confirm that all four command copies survive: 4 x 8 = 32 flip-flops.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v yosys >/dev/null 2>&1 || { echo "ERROR: yosys not found" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
grep -v 'keep_hierarchy' "$root/rod_control_guard.v" > "$tmp/plain.v"
count() {
  yosys -q -p "read_verilog $1; synth_ice40 -flatten -top rod_control_guard; tee -o $tmp/stat stat" >/dev/null
  awk '/SB_DFF/ {n[$1]=$2} END {for (k in n) s+=n[k]; print s+0}' "$tmp/stat"
}
plain=$(count "$tmp/plain.v")
yosys -q -p "read_verilog $root/rod_control_guard.v; synth_ice40 -flatten -top rod_control_guard; tee -o $tmp/stat stat" >/dev/null
kept=$(count "$root/rod_control_guard.v")
echo "flip-flops without attributes: $plain"
echo "flip-flops with attributes: $kept"
[ "$((kept - plain))" -eq 24 ] && echo "PASS: all four command copies kept" || { echo "FAIL: copies were merged"; cat "$tmp/stat"; exit 1; }
