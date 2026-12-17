#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_stepper4_bresenham "$root/docs/img/waveform.png" \
    'start,busy,master_tick,ticks_left:u,step_x,step_y,step_z,step_a,dir_y,done' \
    --t0 40 --t1 518 \
    --title 'stepper4_bresenham: one move of dx=7, dy=-4, dz=2, da=1, with a start ignored while busy (tb_stepper4_bresenham)' \
    -- "$root/rtl/stepper4_bresenham.v" "$root/tb/tb_stepper4_bresenham.v"
