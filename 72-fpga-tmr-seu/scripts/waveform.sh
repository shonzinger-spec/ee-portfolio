#!/bin/sh
# Re-creates docs/img/waveform.png from the project's own generated testbench
# (tmr.sim.make_testbench, default seeded stimulus), simulated with Icarus Verilog.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
PYTHONPATH="$root" python3 -c '
import sys
from tmr.sim import make_stimulus, make_testbench
open(sys.argv[1], "w").write(make_testbench(make_stimulus()))' "$tmp/tb.v"
"$root/../tools/hdl_wave.sh" tb "$root/docs/img/waveform.png" \
    'data_in,upset_a,upset_b,upset_c,state_a,state_b,state_c,voted_state' \
    --t0 20 --t1 300 \
    --title 'tmr_pipeline: single-replica upsets are outvoted (generated testbench, seeded stimulus)' \
    -- "$root/rtl/tmr_pipeline.v" "$tmp/tb.v"
