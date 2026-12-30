#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_traffic_light_fsm "$root/docs/img/waveform.png" \
    'emergency_ns,emergency_ew,phase:u,ns_green,ns_yellow,ns_red,ew_green,ew_yellow,ew_red' \
    --t0 30 --t1 530 \
    --title 'traffic_light_fsm: emergency requests preempt the normal cycle through yellow and all-red (tb_traffic_light_fsm)' \
    -- "$root"/rtl/*.v "$root/tb/tb_traffic_light_fsm.v"
