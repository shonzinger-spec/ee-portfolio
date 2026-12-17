#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_dc_power_telemetry "$root/docs/img/waveform.png" \
    'sample_valid,sample_count:u,windows_completed:u,data_valid,s_axi_araddr,s_axi_arvalid,s_axi_rvalid,s_axi_rdata:u' \
    --t0 30 --t1 650 \
    --title 'dc_power_telemetry: one 16-sample RMS window, then AXI-Lite reads of the results (tb_dc_power_telemetry)' \
    -- "$root/dc_power_telemetry.v" "$root/tb_dc_power_telemetry.v"
