#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_link_core "$root/docs/img/waveform.png" \
    'sr_bit_valid,sr_bit,sr_locked,sr_comma,sr_offset,sr_byte_valid,sr_byte_data,sr_byte_ctrl,sr_code_err' \
    --t0 18640 --t1 18960 \
    --title 'serial_rx_8b10b: comma acquisition, one payload byte, then a malformed word (tb_link_core)' \
    -- -I "$root/rtl" "$root"/rtl/encoder_8b10b.v "$root"/rtl/decoder_8b10b.v "$root"/rtl/rx_word_aligner.v \
       "$root"/rtl/serial_rx_8b10b.v "$root"/rtl/tx_packetizer_8b10b.v "$root/tests/tb_link_core.v"
