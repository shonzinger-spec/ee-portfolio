#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_aes128_pipeline "$root/docs/img/waveform.png" \
    'clk,in_valid,plaintext,valid_pipe,out_valid,ciphertext' \
    --t0 30 --t1 200 \
    --title 'aes128_pipeline: five blocks enter back to back and leave one per cycle (tb_aes128_pipeline)' \
    -- "$root"/rtl/*.v "$root/tb/tb_aes128_pipeline.v"
