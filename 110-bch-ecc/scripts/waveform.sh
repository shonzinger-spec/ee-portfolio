#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_bch15_7_decoder "$root/docs/img/waveform.png" \
    'received,corrected,s1,s2,s3,s4,count:u,fail' \
    --t0 124 --t1 136 \
    --title 'bch15_7_decoder: last error-free codewords, then single-bit errors on one codeword (tb_bch15_7_decoder)' \
    -- "$root/rtl/bch15_7_decoder.v" "$root/rtl/bch15_7_encoder.v" "$root/tb/tb_bch15_7_decoder.v"
