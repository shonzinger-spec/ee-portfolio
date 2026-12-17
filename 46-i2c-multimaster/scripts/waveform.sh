#!/bin/sh
# Re-creates docs/img/waveform.png from the testbench (Icarus Verilog + matplotlib).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
"$root/../tools/hdl_wave.sh" tb_i2c_master_tx "$root/docs/img/waveform.png" \
    'start_a,scl_ab,sda_ab,busy_a,busy_b,lost_a,startseen_b,stopseen_b,done_b' \
    --t0 20 --t1 520 \
    --title 'i2c_master_tx: masters A and B start together on one bus, A loses arbitration (tb_i2c_master_tx)' \
    -- "$root"/rtl/*.v "$root/tb/tb_i2c_master_tx.v"
