#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_obc_dual_boost_pfc "$root/docs/img/waveform.png" \
    'sample_valid,update_done,grid_profile_q15:s,current_b_q15:s,current_reference_q15:u,current_error_a_q15:s,current_error_b_q15:s,duty_a_q15:u,duty_b_q15:u' \
    --t0 50 --t1 280 \
    --title 'obc_dual_boost_pfc: the first five samples, each answered after three clocks (tb_obc_dual_boost_pfc)' \
    -- "$root/obc_dual_boost_pfc.sv" "$root/tb_obc_dual_boost_pfc.sv"
