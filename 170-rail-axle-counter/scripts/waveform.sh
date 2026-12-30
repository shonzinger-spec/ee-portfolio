#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_axle_counter "$root/docs/img/waveform.png" \
    'entry_a,entry_b,exit_a,exit_b,verified_clear,count_in:u,count_out:u,occupancy_count:u,awaiting_verification,signal_lockout,fault' \
    --t0 20 --t1 760 \
    --title 'axle_counter_block: verified empty, then one axle enters and leaves (tb_axle_counter)' \
    -- "$root/rtl/sensor_filter.v" "$root/rtl/direction_decoder.v" \
       "$root/rtl/axle_counter_block.v" "$root/tb/tb_axle_counter.sv"
