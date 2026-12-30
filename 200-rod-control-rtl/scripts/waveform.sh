#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_rod_control_guard "$root/docs/img/waveform.png" \
    'clk,command_valid,command_in,echo_valid,driver_current,channel_enable,mismatch_fault,short_fault,timeout_fault,fault_interrupt' \
    --t0 6 --t1 130 \
    --title 'rod_control_guard: command fan-out, then mismatch and overcurrent faults isolate channels (tb_rod_control_guard)' \
    -- "$root/rod_control_guard.v" "$root/tb_rod_control_guard.v"
