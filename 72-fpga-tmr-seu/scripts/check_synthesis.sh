#!/bin/sh
# Synthesize for iCE40 with the upset inputs tied low, as in a real build, and confirm that
# all three replicas survive: 3 x (3 delay + 1 state) x 16 bits = 192 flip-flops.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v yosys >/dev/null 2>&1 || { echo "ERROR: yosys not found" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/top.v" <<'V'
module top(input clk, input rst, input [15:0] data_in, output [15:0] voted_state);
  tmr_pipeline dut(.clk(clk), .rst(rst), .data_in(data_in), .upset_a(16'd0), .upset_b(16'd0),
                   .upset_c(16'd0), .voted_state(voted_state));
endmodule
V
grep -v 'keep_hierarchy' "$root/rtl/tmr_pipeline.v" > "$tmp/plain.v"
count() {
  yosys -q -p "read_verilog $1 $tmp/top.v; synth_ice40 -flatten -top top; tee -o $tmp/stat stat" >/dev/null
  awk '/SB_DFF/ {n=$2} END {print n+0}' "$tmp/stat"
}
echo "flip-flops without attributes: $(count "$tmp/plain.v")"
kept=$(count "$root/rtl/tmr_pipeline.v")
echo "flip-flops with attributes: $kept"
[ "$kept" -eq 192 ] && echo "PASS: all three replicas kept" || { echo "FAIL: replicas were merged"; exit 1; }
