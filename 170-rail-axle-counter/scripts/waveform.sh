#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_axle_counter "$root/docs/img/waveform.png" \
    'entry_a,entry_b,exit_a,exit_b,count_in:u,count_out:u,occupancy_count:u,signal_lockout,fault' \
    --t0 100 --t1 740 \
    --title 'axle_counter_block: one axle enters the block, then leaves it (tb_axle_counter)' \
    -- "$root/rtl/sensor_filter.v" "$root/rtl/direction_decoder.v" \
       "$root/rtl/axle_counter_block.v" "$root/tb/tb_axle_counter.sv"
