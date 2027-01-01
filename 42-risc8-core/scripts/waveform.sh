#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_risc8 "$root/docs/img/waveform.png" \
    'clk,pc:u,ifid_instr,idex_op,stall,forward_a,forward_b,branch_taken,memwb_rd,memwb_value:u' \
    --t0 355 --t1 475 \
    --title 'risc8: load-use stall, forwarding and a taken branch in the testbench program (tb_risc8)' \
    -- "$root"/rtl/*.v "$root/tb/tb_risc8.v"
