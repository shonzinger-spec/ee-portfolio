#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_cordic16 "$root/docs/img/waveform.png" \
    'clk,reset,in_valid,phase_in:u,out_valid,sin_q15:s,cos_q15:s' \
    --t0 10 --title 'cordic16: spot phases, then a full-turn sweep (Icarus Verilog, tb_cordic16)' \
    -- "$root"/rtl/*.v "$root/tb/tb_cordic16.v"
